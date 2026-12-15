"""
Compara el lector de audio del paquete comun con el lector WAV de su version 0.1.0.

La 0.2.0 lee con PyAV (cualquier formato) en vez de `wave`. Si sobre las grabaciones de
los bancos entrega las mismas muestras, las cifras medidas con la 0.1.0 siguen valiendo
(el motor no cambio entre versiones). Solo imprime numeros: el audio no se muestra.

Uso: .venv/bin/python -m bench.bench_lector_audio [--out bench/resultados/<fecha>_lector_audio.md]
"""

from __future__ import annotations

import argparse
import logging
import sys
import wave
from datetime import datetime
from pathlib import Path

import numpy as np

from logging_config import LOG_FORMAT
from paths import RECORDINGS_DIR

logger = logging.getLogger(__name__)

TRACKS = ("sonido", "microfono")


def _read_wav_v010(path: Path) -> np.ndarray:
    """El lector de la 0.1.0: WAV PCM de 16 bits, mono y 16 kHz, a float32 en [-1, 1]."""
    with wave.open(str(path), "rb") as wav:
        assert (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) == (16000, 1, 2)
        frames = wav.readframes(wav.getnframes())
    return np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0


def _compare(path: Path) -> dict:
    from transcripcion_local import load_audio

    old, new = _read_wav_v010(path), load_audio(path)
    same_len = len(old) == len(new)
    diff = float(np.abs(old - new).max()) if same_len else float("nan")
    return {
        "archivo": path.name,
        "muestras_010": len(old),
        "muestras_nuevo": len(new),
        "dif_max": diff,
        "identicas": same_len and diff == 0.0,
    }


def main() -> int:
    import av
    import transcripcion_local

    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audio-prefix", default=str(RECORDINGS_DIR / "f11b"))
    parser.add_argument("--out", help="ruta del .md con el resultado")
    args = parser.parse_args()
    rows = [_compare(Path(f"{args.audio_prefix}_{track}.wav")) for track in TRACKS]
    lines = [
        f"# Lector de audio del paquete {transcripcion_local.__version__} contra 0.1.0",
        "",
        f"- Fecha: {datetime.now():%Y-%m-%d %H:%M}",
        f"- PyAV {av.__version__}; grabaciones `{Path(args.audio_prefix).name}_*.wav`",
        "",
        "| Archivo | Muestras 0.1.0 | Muestras nuevo | Dif. max. | Identicas |",
        "|---|---|---|---|---|",
        *(
            f"| {r['archivo']} | {r['muestras_010']} | {r['muestras_nuevo']}"
            f" | {r['dif_max']:.3g} | {'si' if r['identicas'] else 'no'} |"
            for r in rows
        ),
    ]
    text = "\n".join(lines) + "\n"
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    logger.info("\n%s", text)
    return 0 if all(r["identicas"] for r in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
