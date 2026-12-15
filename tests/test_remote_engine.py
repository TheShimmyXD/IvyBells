"""Motor remoto: cliente y servidor por TCP en localhost con un motor falso (sin GPU)."""

from __future__ import annotations

import socket
import threading
import time
from collections.abc import Callable, Iterator

import numpy as np
import pytest

import services.service_engine_server as server_module
from domain.transcription.engine import EventCallback, TranscriptEvent
from domain.transcription.remote_protocol import encode_hello
from services.service_engine_server import EngineServer
from services.service_remote_engine import RemoteEngine, RemoteEngineError

TOKEN = "tok-123"
MODEL = "large-v3-turbo"
COMPUTE = "int8"


class FakeEngine:
    """Registra las llamadas; un provisional por feed y un final por fuente al cerrarla."""

    device = ""

    def __init__(self, on_event: EventCallback, fail_on_feed: bool = False) -> None:
        self._on_event = on_event
        self._fail_on_feed = fail_on_feed
        self.fed: list[tuple[str, np.ndarray]] = []
        self.skipped: list[tuple[str, int]] = []
        self.open_sources: set[str] = set()
        self.stopped = threading.Event()

    def start(self) -> None:
        pass

    def feed(self, source: str, samples: np.ndarray) -> None:
        if self._fail_on_feed:
            raise RuntimeError("se cayó la GPU")
        self.fed.append((source, samples))
        self.open_sources.add(source)
        self._on_event(TranscriptEvent(source, False, f"{source} {len(samples)}", 0.0, 0.1))

    def end_source(self, source: str) -> None:
        if source in self.open_sources:
            self.open_sources.discard(source)
            self._on_event(TranscriptEvent(source, True, f"fin {source}", 0.0, 0.2))

    def skip(self, source: str, num_samples: int) -> None:
        self.skipped.append((source, num_samples))

    def stop(self) -> None:
        for source in sorted(self.open_sources):
            self.end_source(source)
        self.stopped.set()


class Harness:
    def __init__(self, fail_on_feed: bool = False) -> None:
        self.engines: list[FakeEngine] = []

        def factory(on_event: EventCallback) -> FakeEngine:
            engine = FakeEngine(on_event, fail_on_feed)
            self.engines.append(engine)
            return engine

        self.server = EngineServer("127.0.0.1", 0, TOKEN, factory, MODEL, COMPUTE, "cuda")
        self.host, self.port = self.server.bind()
        self._thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self._thread.start()

    def client(self, events: list[TranscriptEvent], **kwargs: object) -> RemoteEngine:
        options: dict[str, object] = {"token": TOKEN, "model": MODEL, "compute_type": COMPUTE}
        options.update(kwargs)
        return RemoteEngine(events.append, self.host, self.port, **options)  # type: ignore[arg-type]

    def close(self) -> None:
        self.server.close()
        self._thread.join(timeout=2)


@pytest.fixture
def harness() -> Iterator[Harness]:
    h = Harness()
    yield h
    h.close()


def _eventually(check: Callable[[], bool], timeout_s: float = 3.0) -> None:
    deadline = time.monotonic() + timeout_s
    while not check():
        assert time.monotonic() < deadline, "no se cumplió a tiempo"
        time.sleep(0.01)


def test_session_roundtrip_feeds_skips_and_gets_finals(harness: Harness) -> None:
    events: list[TranscriptEvent] = []
    client = harness.client(events)
    client.start()
    assert client.device == "cuda"
    audio = np.linspace(-0.5, 0.5, 1600, dtype=np.float32)
    client.feed("ellos", audio)
    client.skip("tu", 480)
    client.feed("tu", audio[:320])
    client.end_source("ellos")
    client.stop()

    engine = harness.engines[0]
    assert [source for source, _ in engine.fed] == ["ellos", "tu"]
    assert np.max(np.abs(engine.fed[0][1] - audio)) <= 1 / 32767
    assert engine.skipped == [("tu", 480)]
    assert engine.stopped.is_set()
    assert [(e.source, e.is_final, e.text) for e in events] == [
        ("ellos", False, "ellos 1600"),
        ("tu", False, "tu 320"),
        ("ellos", True, "fin ellos"),
        ("tu", True, "fin tu"),
    ]


def test_long_feed_is_split_but_arrives_whole(harness: Harness) -> None:
    client = harness.client([])
    client.start()
    client.feed("ellos", np.zeros(400_000, dtype=np.float32))
    client.stop()
    fed = harness.engines[0].fed
    assert len(fed) == 3
    assert sum(len(samples) for _, samples in fed) == 400_000


def test_wrong_token_is_rejected(harness: Harness) -> None:
    with pytest.raises(RemoteEngineError, match="token inválido"):
        harness.client([], token="otro").start()
    assert harness.engines == []


def test_other_model_is_rejected(harness: Harness) -> None:
    with pytest.raises(RemoteEngineError, match="tiene large-v3-turbo int8"):
        harness.client([], model="small").start()


def test_second_client_is_busy_until_first_stops(harness: Harness) -> None:
    first = harness.client([])
    first.start()
    with pytest.raises(RemoteEngineError, match="ocupado"):
        harness.client([]).start()
    first.stop()

    def third_connects() -> bool:
        try:
            client = harness.client([])
            client.start()
        except RemoteEngineError:
            return False
        client.stop()
        return True

    _eventually(third_connects)


def test_engine_failure_reaches_the_client() -> None:
    h = Harness(fail_on_feed=True)
    try:
        client = h.client([])
        client.start()

        def feed_fails() -> bool:
            try:
                client.feed("ellos", np.zeros(512, dtype=np.float32))
            except RemoteEngineError as exc:
                assert "se cayó la GPU" in str(exc) or "conexión" in str(exc)
                return True
            return False

        _eventually(feed_fails)
        client.stop()
    finally:
        h.close()


def test_client_cut_without_stop_still_stops_the_engine(harness: Harness) -> None:
    raw = socket.create_connection((harness.host, harness.port), timeout=2)
    raw.sendall(encode_hello(TOKEN, MODEL, COMPUTE))
    assert raw.recv(4096)  # READY
    raw.close()
    _eventually(lambda: bool(harness.engines) and harness.engines[0].stopped.is_set())


def test_silent_client_is_dropped_after_hello_timeout(
    harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(server_module, "HELLO_TIMEOUT_S", 0.2)
    raw = socket.create_connection((harness.host, harness.port), timeout=3)
    assert raw.recv(4096) == b""
    raw.close()
    assert harness.engines == []


def test_unreachable_server_raises_clear_error() -> None:
    probe = socket.socket()
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    with pytest.raises(RemoteEngineError, match="no se pudo conectar"):
        RemoteEngine(lambda _e: None, "127.0.0.1", port, token=TOKEN).start()
