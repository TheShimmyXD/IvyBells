"""Protocolo del motor remoto: tramas, saludo, audio int16 y eventos."""

from __future__ import annotations

import struct

import numpy as np
import pytest

from domain.transcription.engine import TranscriptEvent
from domain.transcription.remote_protocol import (
    MAX_PAYLOAD_BYTES,
    PROTOCOL_VERSION,
    Frame,
    FrameDecoder,
    FrameType,
    ProtocolError,
    decode_control,
    decode_event,
    decode_feed,
    encode_control,
    encode_event,
    encode_feed,
    encode_frame,
    encode_hello,
    hello_error,
)


def _single(data: bytes) -> Frame:
    frames = FrameDecoder().feed(data)
    assert len(frames) == 1
    return frames[0]


def test_decoder_joins_frames_split_byte_by_byte() -> None:
    stream = encode_control(FrameType.STOP) + encode_control(FrameType.ERROR, message="x")
    decoder = FrameDecoder()
    frames: list[Frame] = []
    for byte in stream:
        frames.extend(decoder.feed(bytes([byte])))
    assert [f.kind for f in frames] == [FrameType.STOP, FrameType.ERROR]
    assert decode_control(frames[1]) == {"message": "x"}
    assert decoder.pending_bytes == 0


def test_decoder_keeps_incomplete_frame() -> None:
    data = encode_control(FrameType.READY, device="cuda")
    decoder = FrameDecoder()
    assert decoder.feed(data[:-1]) == []
    assert decoder.pending_bytes == len(data) - 1
    assert decode_control(decoder.feed(data[-1:])[0]) == {"device": "cuda"}


def test_decoder_rejects_unknown_type_and_oversize() -> None:
    with pytest.raises(ProtocolError, match="desconocido"):
        FrameDecoder().feed(struct.pack(">BI", 99, 0))
    with pytest.raises(ProtocolError, match="tope"):
        FrameDecoder().feed(struct.pack(">BI", int(FrameType.FEED), MAX_PAYLOAD_BYTES + 1))
    with pytest.raises(ProtocolError, match="tope"):
        encode_frame(FrameType.FEED, b"\0" * (MAX_PAYLOAD_BYTES + 1))


def test_control_rejects_bad_json() -> None:
    with pytest.raises(ProtocolError, match="JSON"):
        decode_control(Frame(FrameType.READY, b"{no"))
    with pytest.raises(ProtocolError, match="objeto"):
        decode_control(Frame(FrameType.READY, b"[1]"))
    assert decode_control(Frame(FrameType.STOP, b"")) == {}


def test_hello_accepts_right_token_only() -> None:
    data = decode_control(_single(encode_hello("secreto", "large-v3-turbo", "int8")))
    assert data["model"] == "large-v3-turbo" and data["compute_type"] == "int8"
    assert hello_error(data, "secreto") is None
    assert hello_error(data, "otro") == "token inválido"
    assert hello_error({**data, "token": 5}, "secreto") == "token inválido"
    assert "versión" in (hello_error({**data, "version": PROTOCOL_VERSION + 1}, "secreto") or "")


def test_feed_roundtrip_within_one_int16_step() -> None:
    rng = np.random.default_rng(0)
    samples = rng.uniform(-1, 1, 16000).astype(np.float32)
    source, decoded = decode_feed(_single(encode_feed("ellos", samples)))
    assert source == "ellos"
    assert decoded.dtype == np.float32 and decoded.shape == samples.shape
    assert np.max(np.abs(decoded - samples)) <= 1 / 32767


def test_feed_clips_out_of_range_and_weighs_two_bytes_per_sample() -> None:
    data = encode_feed("tu", np.array([2.0, -3.0, 0.0], dtype=np.float32))
    assert len(data) == 5 + 1 + 2 + 3 * 2
    _, decoded = decode_feed(_single(data))
    np.testing.assert_allclose(decoded, [1.0, -1.0, 0.0])


def test_feed_rejects_bad_source_and_odd_pcm() -> None:
    with pytest.raises(ProtocolError, match="fuente"):
        encode_feed("", np.zeros(4, dtype=np.float32))
    with pytest.raises(ProtocolError, match="fuente"):
        encode_feed("x" * 256, np.zeros(4, dtype=np.float32))
    with pytest.raises(ProtocolError, match="mal formado"):
        decode_feed(Frame(FrameType.FEED, b"\x02tu\x00"))
    with pytest.raises(ProtocolError, match="mal formado"):
        decode_feed(Frame(FrameType.FEED, b"\x09tu"))
    with pytest.raises(ProtocolError):
        decode_feed(Frame(FrameType.STOP, b""))


def test_event_roundtrip_keeps_every_field() -> None:
    event = TranscriptEvent("ellos", False, "hola qué tal", 1.25, 2.5, stable_words=2)
    assert decode_event(_single(encode_event(event))) == event


def test_event_rejects_missing_fields_and_wrong_type() -> None:
    with pytest.raises(ProtocolError, match="campos"):
        decode_event(_single(encode_control(FrameType.EVENT, source="ellos")))
    with pytest.raises(ProtocolError, match="EVENT"):
        decode_event(_single(encode_control(FrameType.READY)))
