"""
VRAM de la GPU durante un tiempo: el pico mientras otra máquina usa el servidor del motor.

Uso (desde la raíz del proyecto, en la máquina con la GPU):
    .venv/bin/python -m bench.bench_vram --seconds 480 --tag w11_remoto

Muestrea nvidia-smi cada 0,2 s y deja `bench/resultados/<fecha>_<hora>_vram_<tag>.json` con
la VRAM al empezar y el pico (en MiB, totales de la GPU: incluyen el escritorio y el modelo
que el servidor ya tenga cargado). Sale con 1 si no hay nvidia-smi.
"""

from __future__ import annotations

import argparse
import json
import logging
import time
from datetime import datetime

from logging_config import LOG_FORMAT
from paths import BENCH_RESULTS_DIR, ROOT
from services.service_gpu import VramSampler, gpu_identity, has_nvidia_smi, memory_used_mib

logger = logging.getLogger("bench_vram")


def main() -> int:
    parser = argparse.ArgumentParser(description="Pico de VRAM durante un tiempo")
    parser.add_argument("--seconds", type=float, required=True)
    parser.add_argument("--tag", default="", help="sufijo del archivo de resultados")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
    if not has_nvidia_smi():
        logger.error("Sin nvidia-smi: no hay VRAM que medir")
        return 1
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M")
    before = memory_used_mib()
    with VramSampler() as sampler:
        time.sleep(args.seconds)
    report = {
        "fecha": stamp,
        "equipo": gpu_identity(),
        "segundos": args.seconds,
        "muestras": len(sampler.samples_mib),
        "vram_mib": {"antes": before, "pico": sampler.peak_mib},
    }
    suffix = f"_vram_{args.tag}" if args.tag else "_vram"
    out = BENCH_RESULTS_DIR / f"{stamp}{suffix}.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info(
        "VRAM antes %d MiB, pico %d MiB: %s", before, sampler.peak_mib, out.relative_to(ROOT)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
