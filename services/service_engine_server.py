"""
Servidor del motor: atiende por TCP a una app remota con el modelo ya cargado en esta máquina.

Un cliente a la vez (el modelo cabe una sola vez en la GPU): si llega otro mientras hay una
sesión, se le responde ERROR y se cierra. Cada sesión pide el token impreso al arrancar y
recibe un motor nuevo sobre el mismo modelo.
"""

from __future__ import annotations

import contextlib
import logging
import socket
import threading
from collections.abc import Callable

from domain.transcription.engine import EventCallback, TranscriptEvent, TranscriptionEngine
from domain.transcription.remote_protocol import (
    Frame,
    FrameDecoder,
    FrameType,
    ProtocolError,
    decode_control,
    decode_feed,
    encode_control,
    encode_event,
    hello_error,
)
from services.service_remote_engine import close_socket, recv_frames

logger = logging.getLogger(__name__)

# Quien conecta y no saluda en este tiempo se desconecta (no retiene el puesto).
HELLO_TIMEOUT_S = 10.0
BUSY_MESSAGE = "ocupado: el motor atiende a otro cliente"
# Tope para leer lo que mande un cliente rechazado antes de cerrar (ver `_reject`).
REJECT_DRAIN_S = 2.0

SessionFactory = Callable[[EventCallback], TranscriptionEngine]


class EngineServer:
    """Escucha en `host:port` y conecta cada cliente aceptado con un motor de `session_factory`."""

    def __init__(
        self,
        host: str,
        port: int,
        token: str,
        session_factory: SessionFactory,
        model: str,
        compute_type: str,
        device: str = "",
    ) -> None:
        self._requested = (host, port)
        self._token = token
        self._session_factory = session_factory
        self._model = model
        self._compute_type = compute_type
        # Dónde corre el modelo; se informa al cliente en READY.
        self.device = device
        self._listener: socket.socket | None = None
        self._busy = threading.Lock()
        self._closing = threading.Event()

    def bind(self) -> tuple[str, int]:
        """Abre el puerto y devuelve la dirección real (el puerto 0 elige uno libre)."""
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            listener.bind(self._requested)
            listener.listen(4)
        except OSError:
            listener.close()
            raise
        self._listener = listener
        host, port = listener.getsockname()[:2]
        return host, port

    def serve_forever(self) -> None:
        listener = self._listener
        if listener is None:
            raise RuntimeError("bind() antes de serve_forever()")
        while not self._closing.is_set():
            try:
                conn, peer = listener.accept()
            except OSError:
                if self._closing.is_set():
                    return
                raise
            threading.Thread(
                target=self._serve_or_reject, args=(conn, peer), name="motor-sesion", daemon=True
            ).start()

    def close(self) -> None:
        self._closing.set()
        if self._listener is not None:
            close_socket(self._listener)

    def _serve_or_reject(self, conn: socket.socket, peer: tuple[str, int]) -> None:
        try:
            if not self._busy.acquire(blocking=False):
                logger.warning("Rechazado %s:%s: ya hay una sesión", *peer[:2])
                _reject(conn, BUSY_MESSAGE)
                return
            try:
                _Session(self, conn, peer).run()
            finally:
                self._busy.release()
        except Exception:
            # Frontera del hilo: una sesión rota no debe tumbar el servidor.
            logger.exception("La sesión con %s:%s falló", *peer[:2])
        finally:
            close_socket(conn)


class _Session:
    """Una conexión aceptada: saludo, motor propio y bucle de tramas hasta STOP o corte."""

    def __init__(self, server: EngineServer, conn: socket.socket, peer: tuple[str, int]) -> None:
        self._server = server
        self._conn = conn
        self._peer = f"{peer[0]}:{peer[1]}"
        self._send_lock = threading.Lock()
        self._decoder = FrameDecoder()

    def run(self) -> None:
        pending = self._greet()
        if pending is None:
            return
        engine = self._server._session_factory(self._send_event)
        engine.start()
        logger.info("Sesión abierta con %s", self._peer)
        stopped = False
        try:
            while not stopped:
                for frame in pending:
                    if self._apply(engine, frame):
                        stopped = True
                        break
                if not stopped:
                    pending = recv_frames(self._conn, self._decoder)
        except (OSError, ProtocolError) as exc:
            logger.warning("Sesión con %s cortada: %s", self._peer, exc)
        except Exception as exc:
            _send_quietly(self._conn, encode_control(FrameType.ERROR, message=str(exc)))
            raise
        finally:
            if not stopped:
                # Sin STOP: se cierran las frases igual (sus eventos ya no llegan a nadie).
                engine.stop()
        logger.info("Sesión con %s cerrada", self._peer)

    def _greet(self) -> list[Frame] | None:
        """Valida el HELLO y responde READY; None si se rechaza."""
        server = self._server
        self._conn.settimeout(HELLO_TIMEOUT_S)
        try:
            frames = recv_frames(self._conn, self._decoder)
        except (OSError, ProtocolError) as exc:
            logger.warning("%s no saludó: %s", self._peer, exc)
            return None
        hello = frames.pop(0)
        if hello.kind != FrameType.HELLO:
            error: str | None = f"se esperaba HELLO, llegó {hello.kind.name}"
        else:
            data = decode_control(hello)
            error = hello_error(data, server._token)
            if error is None and (data.get("model"), data.get("compute_type")) != (
                server._model,
                server._compute_type,
            ):
                error = (
                    f"el servidor tiene {server._model} {server._compute_type}; "
                    f"se pidió {data.get('model')} {data.get('compute_type')}"
                )
        if error is not None:
            logger.warning("Rechazado %s: %s", self._peer, error)
            _reject(self._conn, error)
            return None
        self._conn.settimeout(None)
        self._conn.sendall(
            encode_control(
                FrameType.READY,
                device=server.device,
                model=server._model,
                compute_type=server._compute_type,
            )
        )
        return frames

    def _apply(self, engine: TranscriptionEngine, frame: Frame) -> bool:
        """Aplica una trama al motor; True si era STOP (ya respondió STOPPED)."""
        if frame.kind == FrameType.FEED:
            engine.feed(*decode_feed(frame))
            return False
        data = decode_control(frame)
        try:
            if frame.kind == FrameType.END_SOURCE:
                engine.end_source(str(data["source"]))
                return False
            if frame.kind == FrameType.SKIP:
                engine.skip(str(data["source"]), int(data["num_samples"]))  # type: ignore[call-overload]
                return False
        except (KeyError, TypeError, ValueError) as exc:
            raise ProtocolError(f"{frame.kind.name} con campos inválidos") from exc
        if frame.kind == FrameType.STOP:
            engine.stop()
            self._send(encode_control(FrameType.STOPPED))
            return True
        raise ProtocolError(f"trama inesperada del cliente: {frame.kind.name}")

    def _send_event(self, event: TranscriptEvent) -> None:
        try:
            self._send(encode_event(event))
        except OSError as exc:
            # El cliente se fue; el bucle de tramas lo nota al leer.
            logger.debug("Evento sin destino (%s): %s", self._peer, exc)

    def _send(self, data: bytes) -> None:
        with self._send_lock:
            self._conn.sendall(data)


def _send_quietly(conn: socket.socket, data: bytes) -> None:
    with contextlib.suppress(OSError):
        conn.sendall(data)


def _reject(conn: socket.socket, message: str) -> None:
    """
    Manda el ERROR y cierra sin cortar con RST.

    Si el socket se cierra con datos del cliente sin leer (su HELLO), Windows corta con
    RST y el cliente puede perder el ERROR antes de leerlo (WinError 10053). Por eso se
    cierra solo la escritura y se lee lo que quede hasta que el cliente cierre, con tope.
    """
    _send_quietly(conn, encode_control(FrameType.ERROR, message=message))
    with contextlib.suppress(OSError):
        conn.shutdown(socket.SHUT_WR)
        conn.settimeout(REJECT_DRAIN_S)
        while conn.recv(4096):
            pass
