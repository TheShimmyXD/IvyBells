from __future__ import annotations

import numpy as np
import pytest

from services.service_wasapi import (
    WasapiCapture,
    choices_from_dump,
    dump_devices,
    find_microphone,
    to_pcm16_grid,
)

RATE = 16000


class _Device:
    def __init__(self, name: str, isloopback: bool = False, channels: int = 2) -> None:
        self.id = "{0.0.1.00000000}." + name
        self.name = name
        self.isloopback = isloopback
        self.channels = channels


class _Backend:
    """Lo mínimo de `soundcard` que usa el servicio."""

    def __init__(self) -> None:
        self.speakers = [_Device("Altavoces (HDA)"), _Device("Auriculares (USB)")]
        self.mics = [_Device("Micrófono (HDA)", channels=1)]

    def all_speakers(self):
        return self.speakers

    def all_microphones(self, include_loopback: bool = False):
        loopbacks = [_Device(d.name, isloopback=True) for d in self.speakers]
        return (loopbacks if include_loopback else []) + self.mics

    def default_speaker(self):
        return self.speakers[1]

    def default_microphone(self):
        raise RuntimeError("sin micrófono predeterminado")


class _Recorder:
    """Devuelve los trozos dados, avanza un reloj falso y detiene la captura al final."""

    def __init__(self, capture: WasapiCapture, steps: list[tuple[int, float]], now: list[float]):
        self._capture = capture
        self._steps = list(steps)
        self._now = now

    def record(self, numframes=None):
        assert numframes is None
        count, seconds = self._steps.pop(0)
        self._now[0] += seconds
        if not self._steps:
            self._capture._stop_event.set()
        return np.full((count, 1), 0.25, dtype=np.float32)


def _run(steps: list[tuple[int, float]]) -> tuple[WasapiCapture, list[np.ndarray]]:
    now = [0.0]
    blocks: list[np.ndarray] = []
    capture = WasapiCapture("ellos", "x", lambda _s, b: blocks.append(b), clock=lambda: now[0])
    capture._pump(_Recorder(capture, steps, now))
    return capture, blocks


def test_dump_and_choices_follow_the_defaults():
    dump = dump_devices(_Backend())
    choices = choices_from_dump(dump)
    assert [s.name for s in choices.monitors] == ["Altavoces (HDA)", "Auriculares (USB)"]
    assert choices.selected.monitor.name == "Auriculares (USB)"
    # Sin micrófono predeterminado: el primero de la lista.
    assert dump["default_microphone"] is None
    assert choices.selected.microphone.name == "Micrófono (HDA)"


def test_empty_dump_gives_no_sources():
    choices = choices_from_dump({})
    assert choices.monitors == [] and choices.selected.monitor is None


def test_find_microphone_tells_loopback_from_input():
    backend = _Backend()
    assert find_microphone(backend, "Altavoces (HDA)", loopback=True).isloopback
    assert not find_microphone(backend, "Micrófono (HDA)", loopback=False).isloopback
    with pytest.raises(LookupError):
        find_microphone(backend, "Altavoces (HDA)", loopback=False)


def test_pcm16_grid_matches_parec_values():
    out = to_pcm16_grid(np.array([0.5, -1.0, 1.2, 0.00001], dtype=np.float32))
    assert out.tolist() == [0.5, -1.0, 32767 / 32768, 0.0]


def test_steady_audio_is_cut_in_100_ms_blocks_without_padding():
    capture, blocks = _run([(160, 0.01)] * 100)
    assert [len(b) for b in blocks] == [1600] * 10
    assert capture.silence.padded == 0
    assert blocks[0][0] == 0.25


def test_silence_is_filled_by_the_clock():
    # 0,5 s de audio, 1 s en que WASAPI no manda nada, y 0,5 s de audio otra vez.
    steps = [(160, 0.01)] * 50 + [(0, 0.04)] * 25 + [(160, 0.01)] * 50
    capture, blocks = _run(steps)
    emitted = sum(len(b) for b in blocks)
    assert abs(capture.silence.delivered - 2 * RATE) <= 0.15 * RATE
    assert emitted == capture.emitted_samples
    # El relleno queda entre los dos tramos de audio, no al final.
    assert blocks[-1][-1] == 0.25
    assert any(not b.any() for b in blocks)


def test_real_vm_sample_gives_speaker_loopback_and_input():
    import json
    from pathlib import Path

    sample = Path(__file__).parent / "fixtures" / "wasapi" / "2026-12-14_devices.json"
    choices = choices_from_dump(json.loads(sample.read_text(encoding="utf-8")))
    assert choices.selected.monitor.name == "Altavoces (High Definition Audio Device)"
    assert choices.selected.monitor.state == "loopback"
    assert choices.selected.microphone.name == "Entrada de línea (High Definition Audio Device)"
    assert [s.driver for s in choices.monitors + choices.inputs] == ["wasapi", "wasapi"]
