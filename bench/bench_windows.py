"""
Banco de Windows: dispositivos WASAPI y captura con tonos y silencios (corre en la VM).

Uso (desde la raíz del repositorio, en Windows):
    .venv\\Scripts\\python -m bench.bench_windows devices
    .venv\\Scripts\\python -m bench.bench_windows capture --seconds 60
    .venv\\Scripts\\python -m bench.bench_windows engine --live
    .venv\\Scripts\\python -m bench.bench_windows window
    .venv\\Scripts\\python -m bench.bench_windows install --clone C:\\ruta\\clon

`devices` deja la muestra real en `tests/fixtures/wasapi/<fecha>_devices.json`.
`capture` reproduce tonos y silencios por el parlante predeterminado, los graba de su
loopback ("Ellos") y del micrófono ("Tú") con `WasapiCapture`, y deja la tabla en
`bench/resultados/<fecha>_w11_captura.md`. Sale con 1 si no cumple el criterio.
`engine` está en `bench/bench_windows_engine.py` (DLL de CUDA, CPU y `main.py --cli`);
`window`, en `bench/bench_windows_window.py` (IvyBells.exe: API al abrir, 0 Python al cerrar);
`install`, en `bench/bench_windows_install.py` (install.ps1 en un clon y la ventana del menú);
`remote`, en `bench/bench_windows_remote.py` (main.py --cli con el motor de la GPU del host).
"""

from __future__ import annotations

import argparse
import json
import logging
import platform
import sys
import threading
import time
import warnings
from datetime import datetime
from importlib.metadata import version

import numpy as np

from bench.bench_windows_engine import add_engine_parser, run_engine
from bench.bench_windows_install import add_install_parser, run_install
from bench.bench_windows_remote import add_remote_parser, run_remote
from bench.bench_windows_window import add_window_parser, run_window
from domain.bench.capture_check import (
    analyze_windows,
    bytes_per_second,
    detected_tones,
    max_gap_s,
    synthesize,
    tone_schedule,
)
from logging_config import LOG_FORMAT
from paths import BENCH_RESULTS_DIR, ROOT
from services.service_capture import SAMPLE_RATE
from services.service_soundcard import load_soundcard
from services.service_wasapi import WasapiCapture, dump_devices, read_source_choices

logger = logging.getLogger("bench_windows")

FIXTURES_DIR = ROOT / "tests" / "fixtures" / "wasapi"
TONES_HZ = [440.0, 1000.0, 2500.0]
TONE_S = 3.0
GAP_S = 2.0
# Tras el último tramo se sigue grabando: la VM y SPICE retrasan el audio ~1,7 s.
TAIL_S = 3.0
TARGET_BPS = 32000
RATE_TOLERANCE = 0.01
# Un hueco entre bloques de 100 ms mayor que esto cuenta como corte.
MAX_GAP_S = 0.3


def _versions() -> dict[str, str]:
    return {
        "windows": platform.platform(),
        "python": platform.python_version(),
        "soundcard": version("soundcard"),
        "numpy": np.__version__,
    }


def run_devices(_args: argparse.Namespace) -> int:
    dump = {"captured": datetime.now().isoformat(timespec="seconds"), **_versions()}
    dump.update(dump_devices())
    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)
    out = FIXTURES_DIR / f"{datetime.now():%Y-%m-%d}_devices.json"
    out.write_text(json.dumps(dump, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    logger.info("Muestra en %s", out.relative_to(ROOT))
    return 0


class _Collector:
    """Guarda los bloques de una fuente y la hora en que llega cada uno."""

    def __init__(self) -> None:
        self.blocks: list[np.ndarray] = []
        self.arrivals: list[float] = []

    def __call__(self, _source: str, block: np.ndarray) -> None:
        self.arrivals.append(time.monotonic())
        self.blocks.append(block)


def _play(speaker_name: str, signal: np.ndarray) -> None:
    soundcard = load_soundcard()
    speaker = next(s for s in soundcard.all_speakers() if s.name == speaker_name)
    speaker.play(signal, samplerate=SAMPLE_RATE)


def _source_row(name: str, capture: WasapiCapture, collector: _Collector, elapsed: float) -> dict:
    samples = capture.emitted_samples
    bps = bytes_per_second(samples, elapsed) if elapsed > 0 else 0.0
    return {
        "source": name,
        "device": capture.device,
        "samples": samples,
        "bps": bps,
        "error": bps / TARGET_BPS - 1,
        "padded_s": capture.silence.padded / SAMPLE_RATE,
        "max_gap_s": max_gap_s(collector.arrivals),
        "blocks": len(collector.blocks),
    }


def run_capture(args: argparse.Namespace) -> int:
    choices = read_source_choices()
    speaker = choices.selected.monitor
    if speaker is None:
        logger.error("No hay parlante predeterminado")
        return 1
    segments = tone_schedule(args.seconds, TONES_HZ, TONE_S, GAP_S)
    signal = synthesize(segments, SAMPLE_RATE)
    sources = [("ellos", speaker.name)]
    if choices.selected.microphone is not None:
        sources.append(("tu", choices.selected.microphone.name))
    collectors = {name: _Collector() for name, _ in sources}
    captures = {name: WasapiCapture(name, device, collectors[name]) for name, device in sources}
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        start = time.monotonic()
        for capture in captures.values():
            capture.start()
        player = threading.Thread(target=_play, args=(speaker.name, signal), daemon=True)
        player.start()
        player.join(timeout=args.seconds + 30)
        time.sleep(TAIL_S)
        for capture in captures.values():
            capture.stop()
        elapsed = time.monotonic() - start
    discontinuities = sum("discontinuity" in str(w.message) for w in caught)
    rows = [_source_row(n, captures[n], collectors[n], elapsed) for n, _ in sources]

    ellos = collectors["ellos"].blocks
    audio = np.concatenate(ellos) if ellos else np.zeros(0, dtype=np.float32)
    windows = analyze_windows(audio, SAMPLE_RATE)
    counts = detected_tones(windows, TONES_HZ)
    tone_windows = int(round(sum(s.end_s - s.start_s for s in segments if s.freq_hz) / 0.5))

    first = rows[0]
    checks = {
        f"Ellos a {TARGET_BPS} B/s +-1 %": abs(first["error"]) <= RATE_TOLERANCE,
        f"sin huecos (max entre bloques <= {MAX_GAP_S} s)": first["max_gap_s"] <= MAX_GAP_S,
        "cada tono en su frecuencia (+-1 %)": all(c > 0 for c in counts.values()),
    }
    out = BENCH_RESULTS_DIR / f"{datetime.now():%Y-%m-%d}_w11_captura.md"
    out.write_text(
        _report(args, rows, counts, tone_windows, windows, discontinuities, elapsed, checks),
        encoding="utf-8",
    )
    logger.info("Resultado en %s", out.relative_to(ROOT))
    for label, ok in checks.items():
        logger.info("%s: %s", label, "SI" if ok else "NO")
    return 0 if all(checks.values()) else 1


def _report(args, rows, counts, tone_windows, windows, discontinuities, elapsed, checks) -> str:
    lines = [
        f"# Captura WASAPI en la VM win11 ({datetime.now():%Y-%m-%d %H:%M})",
        "",
        "Orden: `python -m bench.bench_windows capture "
        f"--seconds {args.seconds:g}` (`bench/bench_windows.py`).",
        "",
        *[f"- {key}: {value}" for key, value in _versions().items()],
        f"- Calendario: tonos {', '.join(f'{f:g}' for f in TONES_HZ)} Hz de {TONE_S:g} s "
        f"con silencios de {GAP_S:g} s, {args.seconds:g} s; cola {TAIL_S:g} s.",
        f"- Grabado: {elapsed:.2f} s de reloj. Avisos de discontinuidad: {discontinuities}.",
        "",
        "| Fuente | Dispositivo | Muestras | B/s | Error | Relleno (s) | Max hueco (s) |",
        "|---|---|---|---|---|---|---|",
    ]
    for row in rows:
        lines.append(
            f"| {row['source']} | {row['device']} | {row['samples']} | {row['bps']:.0f} "
            f"| {row['error'] * 100:+.2f} % | {row['padded_s']:.2f} | {row['max_gap_s']:.3f} |"
        )
    silent = sum(1 for w in windows if w.is_silent)
    lines += [
        "",
        f"Ventanas de 0,5 s en Ellos: {len(windows)}; en silencio {silent}; "
        f"con tono en el calendario ~{tone_windows}.",
        "",
        "| Tono (Hz) | Ventanas con el pico a +-1 % |",
        "|---|---|",
        *[f"| {freq:g} | {count} |" for freq, count in counts.items()],
        "",
        "## Criterio (FC.4)",
        "",
        *[f"- {label}: {'SI' if ok else 'NO'}" for label, ok in checks.items()],
        "",
        "El retardo de la VM y SPICE no es una cifra de latencia.",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Banco de Windows de IvyBells")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("devices", help="muestra de los dispositivos WASAPI")
    capture = commands.add_parser("capture", help="tonos y silencios por el loopback")
    capture.add_argument("--seconds", type=float, default=60.0)
    add_engine_parser(commands)
    add_window_parser(commands)
    add_install_parser(commands)
    add_remote_parser(commands)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
    if sys.platform != "win32":
        logger.error("Este banco corre en Windows (soundcard y WASAPI)")
        sys.exit(1)
    handlers = {
        "devices": run_devices,
        "capture": run_capture,
        "engine": run_engine,
        "window": run_window,
        "install": run_install,
        "remote": run_remote,
    }
    handler = handlers[args.command]
    sys.exit(handler(args))


if __name__ == "__main__":
    main()
