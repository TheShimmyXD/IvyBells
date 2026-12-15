"""
Protocolo del motor remoto: tramas sobre TCP entre la app y el servidor del motor.

Cada trama es 1 byte de tipo, 4 bytes de largo (big endian) y el cuerpo. El control va en
JSON UTF-8; el audio, como el nombre de la fuente (1 byte de largo y UTF-8) seguido de PCM
int16 little endian a 16 kHz. Sesión: HELLO -> READY (o ERROR), luego FEED, END_SOURCE y
SKIP del cliente y EVENT del servidor; STOP -> STOPPED tras los últimos finales.
"""

from __future__ import annotations

import hmac
import json
import struct
from dataclasses import dataclass
from enum import IntEnum

import numpy as np

from domain.transcription.engine import TranscriptEvent

PROTOCOL_VERSION = 1
# Tope de un cuerpo: un FEED de 1 s pesa 32 kB; algo mucho mayor es un error o un abuso.
MAX_PAYLOAD_BYTES = 1 << 20
MAX_SOURCE_BYTES = 255
_HEADER = struct.Struct(">BI")
_INT16_SCALE = 32767.0


class FrameType(IntEnum):
    """Tipo de trama; el comentario dice quién la manda."""

    HELLO = 1  # cliente: versión, token, modelo y precisión
    READY = 2  # servidor: dispositivo donde corre el modelo
    FEED = 3  # cliente: audio de una fuente
    END_SOURCE = 4  # cliente: cierra la frase de una fuente
    SKIP = 5  # cliente: avanza el reloj de una fuente
    STOP = 6  # cliente: cierra todo
    EVENT = 7  # servidor: texto provisional o final
    ERROR = 8  # servidor: motivo del rechazo o de la falla
    STOPPED = 9  # servidor: ya emitió los finales y libera la sesión


class ProtocolError(ValueError):
    """Trama mal formada, desconocida o demasiado grande."""


@dataclass(frozen=True, slots=True)
class Frame:
    kind: FrameType
    payload: bytes


def encode_frame(kind: FrameType, payload: bytes = b"") -> bytes:
    if len(payload) > MAX_PAYLOAD_BYTES:
        raise ProtocolError(f"cuerpo de {len(payload)} bytes, tope {MAX_PAYLOAD_BYTES}")
    return _HEADER.pack(int(kind), len(payload)) + payload


def encode_control(kind: FrameType, **fields: object) -> bytes:
    """Trama de control con sus campos en JSON."""
    return encode_frame(kind, json.dumps(fields, ensure_ascii=False).encode("utf-8"))


def decode_control(frame: Frame) -> dict[str, object]:
    if frame.kind == FrameType.FEED:
        raise ProtocolError("FEED no es una trama de control")
    try:
        data = json.loads(frame.payload.decode("utf-8")) if frame.payload else {}
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProtocolError(f"JSON inválido en {frame.kind.name}") from exc
    if not isinstance(data, dict):
        raise ProtocolError(f"{frame.kind.name} no trae un objeto JSON")
    return data


class FrameDecoder:
    """Arma tramas a partir de los bytes que llegan por el socket, en trozos de cualquier tamaño."""

    def __init__(self) -> None:
        self._buffer = bytearray()

    def feed(self, data: bytes) -> list[Frame]:
        self._buffer.extend(data)
        frames: list[Frame] = []
        while len(self._buffer) >= _HEADER.size:
            raw_kind, length = _HEADER.unpack_from(self._buffer)
            if length > MAX_PAYLOAD_BYTES:
                raise ProtocolError(f"cuerpo de {length} bytes, tope {MAX_PAYLOAD_BYTES}")
            try:
                kind = FrameType(raw_kind)
            except ValueError as exc:
                raise ProtocolError(f"tipo de trama desconocido: {raw_kind}") from exc
            end = _HEADER.size + length
            if len(self._buffer) < end:
                break
            frames.append(Frame(kind, bytes(self._buffer[_HEADER.size : end])))
            del self._buffer[:end]
        return frames

    @property
    def pending_bytes(self) -> int:
        return len(self._buffer)


# --- Saludo -------------------------------------------------------------------------------


def encode_hello(token: str, model: str, compute_type: str) -> bytes:
    return encode_control(
        FrameType.HELLO,
        version=PROTOCOL_VERSION,
        token=token,
        model=model,
        compute_type=compute_type,
    )


def hello_error(data: dict[str, object], expected_token: str) -> str | None:
    """Motivo para rechazar un HELLO, o None si se acepta (token comparado en tiempo constante)."""
    if data.get("version") != PROTOCOL_VERSION:
        return f"versión de protocolo {data.get('version')!r}, se espera {PROTOCOL_VERSION}"
    token = data.get("token")
    if not isinstance(token, str) or not hmac.compare_digest(
        token.encode("utf-8"), expected_token.encode("utf-8")
    ):
        return "token inválido"
    return None


# --- Audio --------------------------------------------------------------------------------


def _source_bytes(source: str) -> bytes:
    raw = source.encode("utf-8")
    if not raw or len(raw) > MAX_SOURCE_BYTES:
        raise ProtocolError(f"nombre de fuente inválido: {source!r}")
    return raw


def encode_feed(source: str, samples: np.ndarray) -> bytes:
    """Audio float32 en [-1, 1] a PCM int16 (lo fuera de rango se recorta)."""
    raw = _source_bytes(source)
    pcm = np.round(np.clip(samples, -1.0, 1.0) * _INT16_SCALE).astype("<i2")
    return encode_frame(FrameType.FEED, bytes([len(raw)]) + raw + pcm.tobytes())


def decode_feed(frame: Frame) -> tuple[str, np.ndarray]:
    """Devuelve la fuente y su audio como float32 mono."""
    if frame.kind != FrameType.FEED or not frame.payload:
        raise ProtocolError("se esperaba una trama FEED con cuerpo")
    name_len = frame.payload[0]
    name_end = 1 + name_len
    pcm = frame.payload[name_end:]
    if name_len == 0 or len(frame.payload) < name_end or len(pcm) % 2:
        raise ProtocolError("FEED mal formado")
    try:
        source = frame.payload[1:name_end].decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ProtocolError("nombre de fuente no es UTF-8") from exc
    samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / _INT16_SCALE
    return source, samples


# --- Eventos ------------------------------------------------------------------------------


def encode_event(event: TranscriptEvent) -> bytes:
    return encode_control(
        FrameType.EVENT,
        source=event.source,
        is_final=event.is_final,
        text=event.text,
        start_s=event.start_s,
        end_s=event.end_s,
        stable_words=event.stable_words,
    )


def decode_event(frame: Frame) -> TranscriptEvent:
    if frame.kind != FrameType.EVENT:
        raise ProtocolError(f"se esperaba EVENT, llegó {frame.kind.name}")
    data = decode_control(frame)
    try:
        event = TranscriptEvent(
            source=str(data["source"]),
            is_final=bool(data["is_final"]),
            text=str(data["text"]),
            start_s=float(data["start_s"]),  # type: ignore[arg-type]
            end_s=float(data["end_s"]),  # type: ignore[arg-type]
            stable_words=int(data.get("stable_words", 0)),  # type: ignore[call-overload]
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ProtocolError("EVENT con campos faltantes o inválidos") from exc
    return event
