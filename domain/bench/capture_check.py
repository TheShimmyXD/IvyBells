"""
Cuentas puras del banco de captura: tonos con silencios, su frecuencia y la tasa entregada.

Sirven para comprobar que una captura entrega el mismo PCM que `parec` (16 kHz, 16 bits,
mono, 32 000 B/s) sin huecos y con cada tono en su frecuencia.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

BYTES_PER_SAMPLE = 2
# Por debajo de este RMS una ventana cuenta como silencio (unos -60 dBFS).
SILENCE_RMS = 1e-3


@dataclass(frozen=True, slots=True)
class Segment:
    """Un tramo del calendario: un tono de `freq_hz` o silencio (`freq_hz` = 0)."""

    start_s: float
    end_s: float
    freq_hz: float


@dataclass(frozen=True, slots=True)
class Window:
    """Una ventana del audio capturado: su inicio, su RMS y la frecuencia de su pico."""

    start_s: float
    rms: float
    peak_hz: float

    @property
    def is_silent(self) -> bool:
        return self.rms < SILENCE_RMS


def tone_schedule(
    total_s: float, tones_hz: list[float], tone_s: float, gap_s: float
) -> list[Segment]:
    """Tonos en ciclo, cada uno seguido de un silencio, hasta cubrir `total_s`."""
    segments: list[Segment] = []
    t = 0.0
    index = 0
    while t < total_s:
        freq = tones_hz[index % len(tones_hz)]
        end = min(t + tone_s, total_s)
        segments.append(Segment(t, end, freq))
        t = end
        if t < total_s:
            end = min(t + gap_s, total_s)
            segments.append(Segment(t, end, 0.0))
            t = end
        index += 1
    return segments


def synthesize(segments: list[Segment], rate: int, amplitude: float = 0.3) -> np.ndarray:
    """La señal del calendario en float32, para reproducirla por el parlante."""
    parts = []
    for segment in segments:
        count = int(round((segment.end_s - segment.start_s) * rate))
        t = np.arange(count) / rate
        if segment.freq_hz > 0:
            parts.append(amplitude * np.sin(2 * np.pi * segment.freq_hz * t))
        else:
            parts.append(np.zeros(count))
    return np.concatenate(parts).astype(np.float32)


def analyze_windows(samples: np.ndarray, rate: int, window_s: float = 0.5) -> list[Window]:
    """RMS y frecuencia de pico (FFT con ventana de Hann) de cada ventana completa."""
    size = int(window_s * rate)
    hann = np.hanning(size)
    windows = []
    for start in range(0, len(samples) - size + 1, size):
        chunk = samples[start : start + size].astype(np.float64)
        rms = float(np.sqrt(np.mean(chunk**2)))
        spectrum = np.abs(np.fft.rfft(chunk * hann))
        peak_hz = float(np.argmax(spectrum[1:]) + 1) * rate / size
        windows.append(Window(start / rate, rms, peak_hz))
    return windows


def detected_tones(
    windows: list[Window], tones_hz: list[float], tolerance: float = 0.01
) -> dict[float, int]:
    """Por tono, cuántas ventanas con sonido tienen su pico a menos de `tolerance` (fracción)."""
    counts = {freq: 0 for freq in tones_hz}
    for window in windows:
        if window.is_silent:
            continue
        for freq in tones_hz:
            if abs(window.peak_hz - freq) <= tolerance * freq:
                counts[freq] += 1
    return counts


def bytes_per_second(samples: int, elapsed_s: float) -> float:
    """Tasa entregada en bytes por segundo de PCM de 16 bits."""
    if elapsed_s <= 0:
        raise ValueError("El tiempo transcurrido debe ser positivo")
    return samples * BYTES_PER_SAMPLE / elapsed_s


def max_gap_s(arrivals_s: list[float]) -> float:
    """El mayor intervalo entre dos bloques seguidos (0 con menos de dos)."""
    if len(arrivals_s) < 2:
        return 0.0
    return float(np.max(np.diff(arrivals_s)))
