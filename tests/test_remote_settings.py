"""Ajustes del motor remoto, su lugar en app_settings.json y la elección del motor."""

from __future__ import annotations

import threading

import numpy as np
import pytest

import services.service_streaming as streaming
from app.wiring import build_engine_server, engine_factory
from config import AppConfig, load_app_config, save_app_config
from domain.transcription.remote_settings import (
    DEFAULT_REMOTE_HOST,
    DEFAULT_REMOTE_PORT,
    RemoteEngineConfig,
)
from services.service_remote_engine import RemoteEngine


def test_defaults_are_off_and_point_to_the_virtual_bridge() -> None:
    config = RemoteEngineConfig.from_dict(None)
    assert config == RemoteEngineConfig()
    assert (config.enabled, config.host, config.port) == (
        False,
        DEFAULT_REMOTE_HOST,
        DEFAULT_REMOTE_PORT,
    )
    assert not config.is_usable


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ({"enabled": "sí", "port": True}, RemoteEngineConfig()),
        ({"host": "  ", "port": 70000, "token": 5}, RemoteEngineConfig()),
        (
            {"enabled": True, "host": " 10.0.0.2 ", "port": 9000, "token": " t "},
            RemoteEngineConfig(True, "10.0.0.2", 9000, "t"),
        ),
    ],
)
def test_from_dict_is_tolerant(raw: dict, expected: RemoteEngineConfig) -> None:
    assert RemoteEngineConfig.from_dict(raw) == expected


def test_usable_needs_enabled_and_token() -> None:
    assert not RemoteEngineConfig(enabled=True).is_usable
    assert not RemoteEngineConfig(token="x").is_usable
    assert RemoteEngineConfig(enabled=True, token="x").is_usable


def test_app_settings_round_trip_keeps_remote_engine(tmp_path) -> None:
    path = tmp_path / "settings.json"
    original = AppConfig(remote_engine=RemoteEngineConfig(True, "10.0.0.2", 9000, "t"))
    assert save_app_config(original, path)
    assert load_app_config(path) == original
    assert AppConfig.from_dict({}).remote_engine == RemoteEngineConfig()


def test_factory_reads_the_choice_at_each_listening(monkeypatch: pytest.MonkeyPatch) -> None:
    import app.wiring as wiring

    monkeypatch.setattr(wiring, "_whisper_engine", lambda *_args: "local")
    current = {"config": RemoteEngineConfig()}
    create = engine_factory(lambda: current["config"])
    assert create(lambda _e: None, "m", "int8") == "local"
    current["config"] = RemoteEngineConfig(True, "10.0.0.2", 9000, "t")
    engine = create(lambda _e: None, "m", "int8")
    assert isinstance(engine, RemoteEngine)
    current["config"] = RemoteEngineConfig(True, "10.0.0.2", 9000, "")
    assert create(lambda _e: None, "m", "int8") == "local"


def test_built_server_loads_once_and_serves_sessions(monkeypatch: pytest.MonkeyPatch) -> None:
    loads: list[str] = []

    def fake_load(model: str, compute_type: str, *_args: object) -> tuple:
        loads.append(model)
        return (lambda _audio: "hola"), (lambda audio: [0.0] * (len(audio) // 512)), "cpu"

    monkeypatch.setattr(streaming, "load_whisper", fake_load)
    server, load = build_engine_server("127.0.0.1", 0, "tok", "m", "int8")
    host, port = server.bind()
    assert load() == "cpu"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        for _ in range(2):
            client = RemoteEngine(lambda _e: None, host, port, "tok", "m", "int8")
            client.start()
            assert client.device == "cpu"
            client.feed("ellos", np.zeros(2048, dtype=np.float32))
            client.stop()
        assert loads == ["m"]
    finally:
        server.close()
        thread.join(timeout=2)
