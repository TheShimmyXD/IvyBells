from __future__ import annotations

import pytest

from domain.audio.silence_clock import SilenceClock

RATE = 16000


def test_no_padding_while_audio_keeps_up():
    clock = SilenceClock(RATE)
    clock.add(RATE)
    assert clock.missing(1.0) == 0
    assert clock.padded == 0


def test_small_lag_is_tolerated():
    clock = SilenceClock(RATE, max_lag_s=0.15)
    clock.add(RATE)
    assert clock.missing(1.1) == 0


def test_silence_is_filled_up_to_the_clock():
    clock = SilenceClock(RATE, max_lag_s=0.15)
    clock.add(RATE)
    assert clock.missing(3.0) == 2 * RATE
    assert clock.delivered == 3 * RATE
    assert clock.padded == 2 * RATE
    # Ya al día: la siguiente consulta no rellena dos veces.
    assert clock.missing(3.0) == 0


def test_burst_ahead_of_the_clock_is_not_corrected():
    clock = SilenceClock(RATE)
    clock.add(2 * RATE)
    assert clock.missing(1.0) == 0
    assert clock.delivered == 2 * RATE


def test_negative_count_is_rejected():
    with pytest.raises(ValueError):
        SilenceClock(RATE).add(-1)
