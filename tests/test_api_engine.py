"""Pestaña Motor: lectura, guardado y prueba del motor remoto por la API (sin red)."""

from __future__ import annotations

import pytest

pytest.importorskip("fastapi", reason="extra web: ./install.sh (jacck_common)")

from fastapi.testclient import TestClient
from jacck_common.webapi.security import new_token

from app.engine import EngineOptions, greet_server
from app.live import LiveListening
from domain.transcription.remote_settings import DEFAULT_REMOTE_HOST, RemoteEngineConfig
from entrypoints.api.run import create_api
from tests.test_remote_engine import COMPUTE, MODEL, TOKEN, Harness


class _NoEngine:
    def __init__(self, *_args):
        pass


class _Store:
    """Los ajustes en memoria, como `remember` en `run_api`."""

    def __init__(self, config: RemoteEngineConfig | None = None) -> None:
        self.config = config or RemoteEngineConfig()
        self.saved: list[tuple[str, object]] = []

    def remember(self, key: str, value: object) -> None:
        self.saved.append((key, value))
        self.config = value  # type: ignore[assignment]


def _client(tmp_path, engine: EngineOptions) -> TestClient:
    token = new_token()
    api = create_api(token, LiveListening(_NoEngine, tmp_path), engine=engine)
    return TestClient(
        api, base_url="http://127.0.0.1", headers={"Authorization": f"Bearer {token}"}
    )


def test_get_and_set_engine_remembers_the_choice(tmp_path) -> None:
    store = _Store()
    client = _client(tmp_path, EngineOptions(lambda: store.config, store.remember))
    first = client.get("/api/engine").json()
    assert first == {
        "enabled": False,
        "host": DEFAULT_REMOTE_HOST,
        "port": 47615,
        "token": "",
        "usable": False,
    }
    body = {"enabled": True, "host": " 10.0.0.2 ", "port": 9000, "token": " abc "}
    saved = client.post("/api/engine", json=body).json()
    assert saved == {
        "enabled": True,
        "host": "10.0.0.2",
        "port": 9000,
        "token": "abc",
        "usable": True,
    }
    assert store.saved == [("remote_engine", RemoteEngineConfig(True, "10.0.0.2", 9000, "abc"))]
    client.post("/api/engine", json=body)
    assert len(store.saved) == 1, "sin cambios no se vuelve a escribir"


def test_set_engine_rejects_a_bad_port(tmp_path) -> None:
    store = _Store()
    client = _client(tmp_path, EngineOptions(lambda: store.config, store.remember))
    body = {"enabled": True, "host": "h", "port": 70000, "token": "t"}
    assert client.post("/api/engine", json=body).status_code == 422
    assert store.saved == []


def test_probe_without_token_does_not_connect(tmp_path) -> None:
    calls: list[object] = []

    def greet(*args) -> str:
        calls.append(args)
        return "cuda"

    store = _Store(RemoteEngineConfig(enabled=True))
    client = _client(tmp_path, EngineOptions(lambda: store.config, greet=greet))
    result = client.post("/api/engine/probe").json()
    assert result["ok"] is False and "token" in result["text"]
    assert calls == []


def test_probe_reports_device_model_and_time(tmp_path) -> None:
    seen: list[tuple] = []

    def greet(config, model, compute_type) -> str:
        seen.append((config.token, model, compute_type))
        return "cuda"

    store = _Store(RemoteEngineConfig(True, "h", 1, "t"))
    engine = EngineOptions(lambda: store.config, live_model=lambda: "small", greet=greet)
    result = _client(tmp_path, engine).post("/api/engine/probe").json()
    assert result["ok"] is True and result["device"] == "cuda"
    assert result["elapsed_ms"] >= 0
    assert result["text"].startswith("Responde: small en cuda")
    assert seen == [("t", "small", "int8")]


def test_probe_shows_the_failure_reason(tmp_path) -> None:
    def greet(*_args) -> str:
        raise RuntimeError("el motor remoto rechazó la sesión: ocupado")

    store = _Store(RemoteEngineConfig(True, "h", 1, "t"))
    result = (
        _client(tmp_path, EngineOptions(lambda: store.config, greet=greet))
        .post("/api/engine/probe")
        .json()
    )
    assert result == {
        "ok": False,
        "text": "El motor remoto rechazó la sesión: ocupado",
        "elapsed_ms": None,
        "device": "",
    }


def test_greet_server_against_a_real_local_server() -> None:
    """El saludo real (HELLO, READY, STOP) contra el servidor con un motor falso."""
    harness = Harness()
    try:
        config = RemoteEngineConfig(True, harness.host, harness.port, TOKEN)
        assert greet_server(config, MODEL, COMPUTE) == "cuda"
        assert harness.engines[0].stopped.is_set()
    finally:
        harness.close()
