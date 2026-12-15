"""
Humo del paquete servicio-transcripcion-local contra la linea base del motor.

Repite la fila large-v3-turbo int8 del banco del motor (mismas grabaciones f11b, beam 5,
vad_filter) pero a traves del paquete comun, en la GPU y en la CPU, y guarda la fila en
bench/resultados/<fecha>_<hora>_paquete.json.

Mientras IvyBells no lo instale, el paquete se toma de su carpeta hermana:

    PYTHONPATH=../servicio-transcripcion-local .venv/bin/python -m bench.bench_paquete
"""

from __future__ import annotations

import argparse
import json
import logging
import subprocess
import time
from datetime import datetime
from pathlib import Path

from domain.bench.bench_metrics import peak_over_baseline, real_time_factor
from logging_config import LOG_FORMAT
from paths import BENCH_RESULTS_DIR, RECORDINGS_DIR, ROOT

logger = logging.getLogger(__name__)

TRACKS = ("sonido", "microfono")
WARMUP_S = 1.0
OPTIONS = {"language": "es", "beam_size": 5, "vad_filter": True}


def _package_commit(package_dir: Path) -> str:
    done = subprocess.run(
        ["git", "-C", str(package_dir), "rev-parse", "--short", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    return done.stdout.strip() or "desconocido"


def _measure(device: str, tracks: tuple[str, ...], audio_prefix: str, words: bool) -> dict:
    """Carga el motor en `device`, calienta y transcribe cada pista; devuelve su fila."""
    from transcripcion_local import (
        EngineConfig,
        VramSampler,
        has_nvidia_smi,
        load_audio,
        load_engine,
        memory_used_mib,
    )

    audios = {track: load_audio(Path(f"{audio_prefix}_{track}.wav")) for track in tracks}
    baseline_mib = memory_used_mib() if has_nvidia_smi() else 0
    row: dict = {"device_requested": device, "vram_baseline_mib": baseline_mib, "tracks": {}}
    with VramSampler() as sampler:
        engine = load_engine(EngineConfig(device=device, compute_type="int8"))
        row.update(device=engine.device, compute_type=engine.compute_type)
        row["load_s"] = round(engine.load_seconds, 3)
        first = next(iter(audios.values()))
        started = time.perf_counter()
        engine.transcribe(first[: int(WARMUP_S * 16000)], **OPTIONS)
        row["warmup_s"] = round(time.perf_counter() - started, 3)
        for track, audio in audios.items():
            audio_s = len(audio) / 16000
            started = time.perf_counter()
            segments = engine.transcribe(audio, words=words, **OPTIONS)
            compute_s = time.perf_counter() - started
            row["tracks"][track] = {
                "audio_s": round(audio_s, 2),
                "compute_s": round(compute_s, 3),
                "rtf": round(real_time_factor(compute_s, audio_s), 4),
                "segments": len(segments),
                "words": sum(len(seg.words) for seg in segments),
            }
            logger.info("%s %s: RTF %.4f", engine.device, track, row["tracks"][track]["rtf"])
    row["vram_peak_mib"] = peak_over_baseline(sampler.samples_mib, baseline_mib)
    return row


def main() -> None:
    parser = argparse.ArgumentParser(description="Humo del paquete de transcripcion comun")
    parser.add_argument("--devices", nargs="+", default=["cuda", "cpu"])
    parser.add_argument("--cpu-tracks", nargs="+", default=["sonido"])
    parser.add_argument("--audio-prefix", default=str(RECORDINGS_DIR / "f11b"))
    parser.add_argument("--words", action="store_true", help="pide palabras con tiempos")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)

    from transcripcion_local import engine_versions, gpu_identity, prepare_cuda_libraries

    prepare_cuda_libraries("bench.bench_paquete", ROOT)
    package_dir = ROOT.parent / "servicio-transcripcion-local"
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M")
    result = {
        "fecha": stamp,
        "equipo": gpu_identity(),
        "versiones": engine_versions(),
        "paquete_commit": _package_commit(package_dir),
        "modelo": "large-v3-turbo",
        "opciones": {**OPTIONS, "words": args.words},
        "audio": Path(args.audio_prefix).name,
        "filas": [],
    }
    for device in args.devices:
        tracks = TRACKS if device == "cuda" else tuple(args.cpu_tracks)
        result["filas"].append(_measure(device, tracks, args.audio_prefix, args.words))
    BENCH_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out = BENCH_RESULTS_DIR / f"{stamp}_paquete.json"
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    logger.info("Resultado en %s", out.relative_to(ROOT))


if __name__ == "__main__":
    main()
