from __future__ import annotations

import numpy as np
import pytest

from domain.bench.capture_check import (
    analyze_windows,
    bytes_per_second,
    detected_tones,
    max_gap_s,
    synthesize,
    tone_schedule,
)

RATE = 16000


def test_schedule_alternates_tones_and_silences_up_to_the_total():
    segments = tone_schedule(12.0, [440, 1000], tone_s=3.0, gap_s=2.0)
    assert [s.freq_hz for s in segments] == [440, 0, 1000, 0, 440]
    assert segments[-1].end_s == 12.0


def test_synthesized_tones_are_found_at_their_frequency():
    tones = [440.0, 1000.0, 2500.0]
    segments = tone_schedule(15.0, tones, tone_s=3.0, gap_s=2.0)
    signal = synthesize(segments, RATE)
    assert len(signal) == 15 * RATE
    windows = analyze_windows(signal, RATE)
    counts = detected_tones(windows, tones)
    assert all(count >= 5 for count in counts.values())
    silent = [w for w in windows if w.is_silent]
    assert len(silent) == 12


def test_rate_and_gaps():
    assert bytes_per_second(16000 * 60, 60.0) == 32000
    assert max_gap_s([0.0, 0.1, 0.35, 0.4]) == pytest.approx(0.25)
    assert max_gap_s([1.0]) == 0.0
    with pytest.raises(ValueError):
        bytes_per_second(1, 0)


def test_noise_is_not_taken_for_a_tone():
    rng = np.random.default_rng(0)
    windows = analyze_windows(rng.normal(0, 0.1, RATE).astype(np.float32), RATE)
    assert sum(detected_tones(windows, [1000.0]).values()) == 0
