from __future__ import annotations

import wave

import numpy as np
import pytest

from services.service_whisper import TranscriptionError, load_audio


def _write_wav(path, samples, rate=16000, channels=1):
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(channels)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(samples.astype(np.int16).tobytes())


def test_load_audio_returns_float32_in_unit_range(tmp_path):
    samples = (np.sin(np.linspace(0, 100, 16000)) * 16384).astype(np.int16)
    path = tmp_path / "tono.wav"
    _write_wav(path, samples)
    audio = load_audio(path)
    assert audio.dtype == np.float32
    assert len(audio) == 16000
    assert np.abs(audio).max() == pytest.approx(0.5, abs=1e-3)


def test_load_audio_resamples_other_rates_and_channels(tmp_path):
    # Desde el paquete 0.2.0 se lee con PyAV: cualquier frecuencia y canales a mono 16 kHz.
    path = tmp_path / "44k_estereo.wav"
    _write_wav(path, np.zeros(44100 * 2, dtype=np.int16), rate=44100, channels=2)
    audio = load_audio(path)
    assert audio.dtype == np.float32
    assert len(audio) == pytest.approx(16000, abs=200)


def test_load_audio_rejects_a_file_that_is_not_audio(tmp_path):
    path = tmp_path / "texto.wav"
    path.write_text("no es audio", encoding="utf-8")
    with pytest.raises(TranscriptionError):
        load_audio(path)
