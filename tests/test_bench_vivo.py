from __future__ import annotations

from bench.bench_vivo import _Recorder, _summarize, remote_target
from domain.transcription.engine import TranscriptEvent
from domain.transcription.remote_settings import RemoteEngineConfig


def _event(source: str, end_s: float, is_final: bool = True) -> TranscriptEvent:
    return TranscriptEvent(
        source=source, text="hola", start_s=end_s - 1.0, end_s=end_s, is_final=is_final
    )


def test_summary_splits_final_latency_by_source():
    recorder = _Recorder()
    recorder.received = [
        (2.0, _event("ellos", 1.0)),
        (3.5, _event("tu", 3.0)),
        (6.0, _event("ellos", 5.0, is_final=False)),
        (8.0, _event("ellos", 5.0)),
    ]
    summary = _summarize(recorder)
    assert summary["frases_finales"] == 3
    assert summary["por_fuente"]["ellos"]["frases_finales"] == 2
    assert summary["por_fuente"]["ellos"]["max"] == 3.0
    assert summary["por_fuente"]["tu"]["mediana"] == 0.5


def test_remote_target_uses_settings_unless_overridden():
    config = RemoteEngineConfig(enabled=True, host="192.168.122.1", port=47615, token="x")
    assert remote_target(config, "", 0) == ("192.168.122.1", 47615)
    assert remote_target(config, "127.0.0.1", 0) == ("127.0.0.1", 47615)
    assert remote_target(config, "", 5000) == ("192.168.122.1", 5000)


def test_latency_footer_reads_each_channel():
    from bench.bench_windows_remote import parse_latency_footer

    lines = [
        "## Latencia",
        "",
        "- Ellos: mediana 1,5 s, p90 2,4 s (125 frases)",
        "- Tú: mediana 0,9 s, p90 1,1 s (1 frase)",
    ]
    assert parse_latency_footer(lines) == {
        "Ellos": {"mediana": 1.5, "p90": 2.4, "frases": 125},
        "Tú": {"mediana": 0.9, "p90": 1.1, "frases": 1},
    }
