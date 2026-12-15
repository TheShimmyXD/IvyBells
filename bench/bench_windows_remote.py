"""
Banco del motor remoto desde Windows: la VM captura y la GPU del host transcribe.

Uso (en la VM, con `main.py --servidor-motor` corriendo en la sobremesa y el motor remoto
elegido en Configuración, con su token):
    .venv\\Scripts\\python -m bench.bench_windows remote --wav C:\\ruta\\f11b_sonido.wav --repeat 2

Lanza `main.py --cli`, reproduce el WAV por el parlante las veces pedidas y la detiene con
CTRL_BREAK_EVENT. La latencia sale del pie de la transcripción, como en el uso real: desde que
el VAD cierra la frase (reloj del audio capturado) hasta el texto final, así que el retardo de
SPICE entre el parlante y el loopback no entra en la cifra. La VRAM se mide en el host con
`python -m bench.bench_vram`. Deja `bench/resultados/<fecha>_w11_remoto[_<tag>].md`; sale
con 1 si no cumple el criterio. Los canales cerrados en Configuración no se transcriben.
"""

from __future__ import annotations

import argparse
import logging
import re
from datetime import datetime
from pathlib import Path

from bench.bench_windows_engine import run_live
from domain.transcription.live_state import CPU_NOTICE
from paths import BENCH_RESULTS_DIR, ROOT

logger = logging.getLogger("bench_windows")

REMOTE_MARK = "Motor remoto en"
MIN_PHRASES = 20
# "- Ellos: mediana 1,5 s, p90 2,4 s (125 frases)"
_FOOTER_LINE = re.compile(
    r"^- (?P<label>[^:]+): mediana (?P<median>[\d,.]+) s, p90 (?P<p90>[\d,.]+) s "
    r"\((?P<count>\d+) frases?\)"
)


def parse_latency_footer(lines: list[str]) -> dict[str, dict]:
    """Lee la sección "## Latencia" de una transcripción: canal -> mediana, p90 y frases."""
    found: dict[str, dict] = {}
    for line in lines:
        match = _FOOTER_LINE.match(line.strip())
        if match:
            found[match["label"]] = {
                "mediana": float(match["median"].replace(",", ".")),
                "p90": float(match["p90"].replace(",", ".")),
                "frases": int(match["count"]),
            }
    return found


def _remote_line(log: str) -> str:
    return next((line.strip() for line in log.splitlines() if REMOTE_MARK in line), "")


def run_remote(args: argparse.Namespace) -> int:
    wav = Path(args.wav)
    if not wav.is_file():
        logger.error("No existe el WAV %s", wav)
        return 1
    log_path = BENCH_RESULTS_DIR / f"{datetime.now():%Y-%m-%d}_w11_remoto_cli.log"
    live = run_live(wav, args.model, args.tail, log_path, repeat=args.repeat)
    path = live.get("transcript")
    lines = path.read_text(encoding="utf-8").splitlines() if path else []
    latency = parse_latency_footer(lines)
    ellos = latency.get("Ellos", {})
    checks = {
        "la escucha va al motor remoto": bool(_remote_line(live["log"])),
        "sin aviso de CPU": CPU_NOTICE not in live["log"],
        f"Ellos con {MIN_PHRASES} frases o más": ellos.get("frases", 0) >= MIN_PHRASES,
    }
    suffix = f"_{args.tag}" if args.tag else ""
    out = BENCH_RESULTS_DIR / f"{datetime.now():%Y-%m-%d}_w11_remoto{suffix}.md"
    out.write_text(_report(args, wav, live, path, latency, checks), encoding="utf-8")
    logger.info("Resultado en %s", out.relative_to(ROOT))
    for label, ok in checks.items():
        logger.info("%s: %s", label, "SI" if ok else "NO")
    return 0 if all(checks.values()) else 1


def _report(args, wav: Path, live: dict, path, latency: dict, checks: dict) -> str:
    lines = [
        f"# Motor remoto desde la VM win11 ({datetime.now():%Y-%m-%d %H:%M})",
        "",
        f"Orden: `python -m bench.bench_windows remote --wav {wav.name} --repeat {args.repeat} "
        f"{f'--tag {args.tag} ' if args.tag else ''}--model {args.model}` "
        "(`bench/bench_windows_remote.py`).",
        "",
    ]
    if live["ready_s"] is None:
        tail = live["log"].strip().splitlines()[-5:]
        return "\n".join([*lines, "No llegó a escuchar. Final del log:", "", *tail, ""])
    lines += [
        f"- {_remote_line(live['log']) or 'sin línea del motor remoto'}",
        f"- Listo para escuchar a los {live['ready_s']:.1f} s; cola {args.tail:g} s; "
        f"salida {live['exit_code']}.",
        f"- Transcripción: `{path.relative_to(ROOT).as_posix() if path else 'ninguna'}`.",
        "",
        "## Latencia final (pie de la transcripción)",
        "",
        "| Canal | Frases | Mediana (s) | p90 (s) |",
        "|---|---|---|---|",
        *[
            f"| {label} | {row['frases']} | {row['mediana']:.1f} | {row['p90']:.1f} |"
            for label, row in latency.items()
        ],
        "",
        "## Criterio (FC.8)",
        "",
        *[f"- {label}: {'SI' if ok else 'NO'}" for label, ok in checks.items()],
        "",
    ]
    return "\n".join(lines)


def add_remote_parser(commands) -> None:
    remote = commands.add_parser(
        "remote", help="main.py --cli con el motor remoto de Configuración"
    )
    remote.add_argument("--wav", required=True, help="grabación que suena por el parlante")
    remote.add_argument("--repeat", type=int, default=1, help="veces que suena el WAV")
    remote.add_argument("--model", default="large-v3-turbo")
    remote.add_argument("--tail", type=float, default=30.0, help="espera tras el audio (s)")
    remote.add_argument("--tag", default="", help="sufijo del informe (p. ej. un_canal)")
