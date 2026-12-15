"""
Motor remoto: cumple `TranscriptionEngine` mandando el audio a un servidor del motor por TCP.

`feed`, `end_source` y `skip` solo envían (no esperan al modelo); los eventos llegan en un
hilo lector y se entregan a `on_event` desde ese hilo. Si la conexión se pierde, el siguiente
envío lanza `RemoteEngineError` y la escucha termina con ese motivo.
"""

from __future__ import annotations

import contextlib
import logging
import socket
import threading
from collections.abc import Callable

import numpy as np

from domain.transcription.engine import COMPUTE_TYPE, DEFAULT_MODEL, EventCallback
from domain.transcription.remote_protocol import (
    Frame,
    FrameDecoder,
    FrameType,
    ProtocolError,
    decode_control,
    decode_event,
    encode_control,
    encode_feed,
    encode_hello,
)

logger = logging.getLogger(__name__)

DEFAULT_PORT = 47615
CONNECT_TIMEOUT_S = 5.0
# El servidor ya tiene el modelo cargado; READY tarda lo que tarde la red.
READY_TIMEOUT_S = 15.0
# Al cerrar, el servidor transcribe las frases abiertas antes de STOPPED.
STOP_TIMEOUT_S = 60.0
# Un FEED muy largo se parte (10 s de audio son 320 kB, lejos del tope de la trama).
FEED_CHUNK_SAMPLES = 160_000
_RECV_BYTES = 65536

Connect = Callable[[tuple[str, int], float], socket.socket]


class RemoteEngineError(RuntimeError):
    """El servidor rechazó la sesión o la conexión se perdió."""


class RemoteEngine:
    """Cliente del servidor del motor (una conexión por escucha)."""

    def __init__(
        self,
        on_event: EventCallback,
        host: str,
        port: int = DEFAULT_PORT,
        token: str = "",
        model: str = DEFAULT_MODEL,
        compute_type: str = COMPUTE_TYPE,
        connect: Connect = socket.create_connection,
        stop_timeout_s: float = STOP_TIMEOUT_S,
    ) -> None:
        self._on_event = on_event
        self._address = (host, port)
        self._token = token
        self._model = model
        self._compute_type = compute_type
        self._connect = connect
        self._stop_timeout_s = stop_timeout_s
        self.device = ""
        self._sock: socket.socket | None = None
        self._send_lock = threading.Lock()
        self._reader: threading.Thread | None = None
        self._stopped = threading.Event()
        self._failure: str | None = None

    def start(self) -> None:
        host, port = self._address
        try:
            sock = self._connect(self._address, CONNECT_TIMEOUT_S)
        except OSError as exc:
            raise RemoteEngineError(
                f"no se pudo conectar al motor en {host}:{port}: {exc}"
            ) from exc
        try:
            sock.settimeout(READY_TIMEOUT_S)
            sock.sendall(encode_hello(self._token, self._model, self._compute_type))
            decoder = FrameDecoder()
            frames = recv_frames(sock, decoder)
            first = frames.pop(0)
            data = decode_control(first)
            if first.kind == FrameType.ERROR:
                raise RemoteEngineError(f"el motor remoto rechazó la sesión: {data.get('message')}")
            if first.kind != FrameType.READY:
                raise ProtocolError(f"se esperaba READY, llegó {first.kind.name}")
            sock.settimeout(None)
        except (OSError, ProtocolError) as exc:
            sock.close()
            raise RemoteEngineError(f"el motor en {host}:{port} no respondió bien: {exc}") from exc
        except RemoteEngineError:
            sock.close()
            raise
        self.device = str(data.get("device", ""))
        self._sock = sock
        logger.info("Motor remoto en %s:%s listo (%s)", host, port, self.device or "?")
        self._reader = threading.Thread(
            target=self._read_loop, args=(sock, decoder, frames), name="motor-remoto", daemon=True
        )
        self._reader.start()

    def feed(self, source: str, samples: np.ndarray) -> None:
        for begin in range(0, len(samples), FEED_CHUNK_SAMPLES):
            self._send(encode_feed(source, samples[begin : begin + FEED_CHUNK_SAMPLES]))

    def end_source(self, source: str) -> None:
        self._send(encode_control(FrameType.END_SOURCE, source=source))

    def skip(self, source: str, num_samples: int) -> None:
        self._send(encode_control(FrameType.SKIP, source=source, num_samples=num_samples))

    def stop(self) -> None:
        """Pide los finales y espera STOPPED; no lanza, porque corre al cerrar la escucha."""
        sock = self._sock
        if sock is None:
            return
        try:
            self._send(encode_control(FrameType.STOP))
            if not self._stopped.wait(self._stop_timeout_s):
                logger.error("El motor remoto no cerró en %.0f s", self._stop_timeout_s)
        except RemoteEngineError as exc:
            logger.error("Cierre del motor remoto: %s", exc)
        finally:
            self._sock = None
            close_socket(sock)
            if self._reader is not None:
                self._reader.join(timeout=5.0)

    def _send(self, data: bytes) -> None:
        sock = self._sock
        if self._failure is not None or sock is None:
            raise RemoteEngineError(self._failure or "el motor remoto no está conectado")
        try:
            with self._send_lock:
                sock.sendall(data)
        except OSError as exc:
            self._failure = f"se perdió la conexión con el motor remoto: {exc}"
            raise RemoteEngineError(self._failure) from exc

    def _read_loop(self, sock: socket.socket, decoder: FrameDecoder, pending: list[Frame]) -> None:
        try:
            for frame in pending:
                self._handle(frame)
            while not self._stopped.is_set():
                frames = recv_frames(sock, decoder)
                for frame in frames:
                    self._handle(frame)
        except (OSError, ProtocolError) as exc:
            if not self._stopped.is_set() and self._sock is not None:
                self._failure = self._failure or f"se perdió la conexión con el motor remoto: {exc}"
                logger.error("%s", self._failure)
        except Exception:
            # Frontera del hilo: un manejador que falla no debe dejar la escucha colgada.
            logger.exception("Falló el manejo de un evento del motor remoto")
            self._failure = self._failure or "falló el manejo de un evento del motor remoto"
        finally:
            self._stopped.set()

    def _handle(self, frame: Frame) -> None:
        if frame.kind == FrameType.EVENT:
            self._on_event(decode_event(frame))
        elif frame.kind == FrameType.STOPPED:
            self._stopped.set()
        elif frame.kind == FrameType.ERROR:
            message = decode_control(frame).get("message")
            self._failure = f"el motor remoto falló: {message}"
            logger.error("%s", self._failure)
        else:
            raise ProtocolError(f"trama inesperada del servidor: {frame.kind.name}")


def recv_frames(sock: socket.socket, decoder: FrameDecoder) -> list[Frame]:
    """Lee hasta tener al menos una trama completa; OSError si la conexión se cierra."""
    while True:
        data = sock.recv(_RECV_BYTES)
        if not data:
            raise ConnectionError("la conexión se cerró")
        frames = decoder.feed(data)
        if frames:
            return frames


def close_socket(sock: socket.socket) -> None:
    with contextlib.suppress(OSError):
        sock.shutdown(socket.SHUT_RDWR)
    sock.close()
