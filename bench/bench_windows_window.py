"""
Banco de la ventana en Windows: el IvyBells.exe del CI con el `.venv` del proyecto.

Uso (desde la raíz del repositorio, en Windows, con `IvyBells.exe` en esa raíz):
    .venv\\Scripts\\python -m bench.bench_windows window [--rounds 2]

Cada vuelta abre el exe, espera que un Python nuevo escuche en 127.0.0.1 (la API) y lo
cierra de una de dos formas:
- `close`: `taskkill` sin /F, que manda WM_CLOSE a la ventana (como la X).
- `kill`: `taskkill /F` solo al exe (la ventana muere de golpe; el tubo se cierra).
Después cuenta los Python nuevos que quedan y mira en `logs/ivybells.log` si la API apagó
sola. Deja la tabla en `bench/resultados/<fecha>_w11_ventana.md`; sale con 1 si no cumple.
"""

from __future__ import annotations

import argparse
import logging
import platform
import subprocess
import time
from datetime import datetime
from pathlib import Path

from domain.bench.window_check import (
    Round,
    parse_listening_ports,
    parse_tasklist_pids,
    window_checks,
)
from paths import BENCH_RESULTS_DIR, LOG_FILE, ROOT

logger = logging.getLogger(__name__)

POLL_S = 0.1
# El Python de la API apaga en ~0,3 s en Linux; la gracia del sidecar es 5 s.
GONE_LIMIT_S = 10.0
API_SHUTDOWN_LINE = "API local apagada"
MODES = ("close", "kill")


def run_quiet(args: list[str]) -> str:
    out = subprocess.run(args, capture_output=True, check=False)
    return out.stdout.decode("oem", "replace")


# python.exe y el intérprete que lance: con el Python de la Tienda, el python.exe del venv
# es un lanzador y quien escucha es python3.12.exe.
PYTHON_IMAGES = "python*"


def image_pids(image: str) -> set[int]:
    return parse_tasklist_pids(
        run_quiet(["tasklist", "/FI", f"IMAGENAME eq {image}", "/NH", "/FO", "CSV"])
    )


def wait_for(condition, limit_s: float) -> float | None:
    """Segundos hasta que `condition()` se cumple, o None si pasa `limit_s`."""
    started = time.perf_counter()
    while time.perf_counter() - started < limit_s:
        if condition():
            return time.perf_counter() - started
        time.sleep(POLL_S)
    return None


def _log_size() -> int:
    return LOG_FILE.stat().st_size if LOG_FILE.exists() else 0


def _log_since(offset: int) -> str:
    if not LOG_FILE.exists():
        return ""
    with LOG_FILE.open("rb") as handle:
        handle.seek(offset)
        return handle.read().decode("utf-8", "replace")


def run_round(exe: Path, mode: str, open_limit_s: float, settle_s: float) -> Round:
    before = image_pids(PYTHON_IMAGES)
    log_offset = _log_size()
    started = time.perf_counter()
    window = subprocess.Popen([str(exe)], cwd=exe.parent)

    def api_listening() -> bool:
        new = image_pids(PYTHON_IMAGES) - before
        ports = parse_listening_ports(run_quiet(["netstat", "-ano", "-p", "TCP"]))
        return any(pid in ports for pid in new)

    api_s = wait_for(api_listening, open_limit_s)
    started_pythons = image_pids(PYTHON_IMAGES) - before
    logger.info("%s: API en %s s, %d Python nuevos", mode, api_s, len(started_pythons))
    time.sleep(settle_s)

    flags = ["/F"] if mode == "kill" else []
    closed_at = time.perf_counter()
    run_quiet(["taskkill", *flags, "/PID", str(window.pid)])
    exe_gone_s = wait_for(lambda: window.poll() is not None, GONE_LIMIT_S)
    pythons_gone_s = wait_for(
        lambda: not (image_pids(PYTHON_IMAGES) & started_pythons), GONE_LIMIT_S
    )
    left = image_pids(PYTHON_IMAGES) & started_pythons
    if window.poll() is None:
        window.kill()
    graceful = API_SHUTDOWN_LINE in _log_since(log_offset)
    logger.info(
        "%s: exe fuera en %s s, Python fuera en %s s, quedan %d (abierto %.1f s)",
        mode,
        exe_gone_s,
        pythons_gone_s,
        len(left),
        closed_at - started,
    )
    return Round(
        mode=mode,
        api_s=api_s,
        pythons_started=len(started_pythons),
        exe_gone_s=exe_gone_s,
        pythons_gone_s=pythons_gone_s,
        pythons_left=len(left),
        graceful=graceful,
    )


def run_window(args: argparse.Namespace) -> int:
    exe = Path(args.exe).resolve()
    if not exe.exists():
        logger.error("Falta %s (artefacto IvyBells-windows del CI)", exe)
        return 1
    rounds = [
        run_round(exe, mode, args.open_limit, args.settle)
        for _ in range(args.rounds)
        for mode in MODES
    ]
    checks = window_checks(rounds)
    stamp = datetime.now()
    out = BENCH_RESULTS_DIR / f"{stamp:%Y-%m-%d}_w11_ventana.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(_report(exe, stamp, rounds, checks), encoding="utf-8")
    logger.info("Resultado en %s", out)
    return 0 if all(checks.values()) else 1


def _cell(value: float | None) -> str:
    return "-" if value is None else f"{value:.2f}".replace(".", ",")


def _report(exe: Path, stamp: datetime, rounds: list[Round], checks: dict[str, bool]) -> str:
    lines = [
        f"# Ventana en Windows ({stamp:%Y-%m-%d %H:%M})",
        "",
        f"- Sistema: {platform.platform()}",
        f"- Exe: `{exe.name}` ({exe.stat().st_size / 1e6:.1f} MB), raíz `{ROOT.name}`",
        "- `close`: taskkill sin /F (WM_CLOSE, como la X); `kill`: taskkill /F solo al exe.",
        "",
        "| Vuelta | Modo | API (s) | Python nuevos | Exe fuera (s) | Python fuera (s) "
        "| Quedan | Apagó sola |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for index, r in enumerate(rounds, start=1):
        lines.append(
            f"| {index} | {r.mode} | {_cell(r.api_s)} | {r.pythons_started} "
            f"| {_cell(r.exe_gone_s)} | {_cell(r.pythons_gone_s)} | {r.pythons_left} "
            f"| {'SI' if r.graceful else 'NO'} |"
        )
    lines += [
        "",
        "## Criterio (FC.6)",
        "",
        *[f"- {label}: {'SI' if ok else 'NO'}" for label, ok in checks.items()],
        "",
        "Los tiempos incluyen el sondeo de tasklist y netstat (0,1 s más lo que tarden) y el "
        "retardo de la VM: no son cifras de la ventana en una máquina real.",
        "",
    ]
    return "\n".join(lines)


def add_window_parser(commands) -> None:
    window = commands.add_parser("window", help="IvyBells.exe: API al abrir y 0 Python al cerrar")
    window.add_argument("--exe", default=str(ROOT / "IvyBells.exe"))
    window.add_argument("--rounds", type=int, default=2, help="vueltas de close y kill")
    window.add_argument("--open-limit", type=float, default=60.0, help="espera de la API (s)")
    window.add_argument("--settle", type=float, default=3.0, help="ventana abierta (s)")
