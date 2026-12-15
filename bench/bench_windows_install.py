"""
Banco del instalador en Windows: `install.ps1` en un clon limpio y la ventana desde el menú.

Uso (desde la raíz del repositorio con su `.venv`, en Windows; el clon es otra carpeta):
    .venv\\Scripts\\python -m bench.bench_windows install --clone C:\\ruta\\clon [--exe RUTA]
        [--python RUTA]

Corre `install.ps1` del clon (con `-Exe` si se da; si no, baja la ventana del release),
mide el tiempo y lo que ocupa la carpeta, mira que el acceso del menú Inicio apunte al
`IvyBells.exe` del clon, lo abre como lo abre el menú (`os.startfile` sobre el acceso),
espera que un Python nuevo escuche (la API) y cierra la ventana como la X. Deja la salida
del instalador y la tabla en `bench/resultados/<fecha>_w11_instalador.{log,md}`; sale con 1
si algo no cumple.
"""

from __future__ import annotations

import argparse
import logging
import os
import platform
import subprocess
import time
from datetime import datetime
from pathlib import Path

from bench.bench_windows_window import GONE_LIMIT_S, image_pids, run_quiet, wait_for
from domain.bench.window_check import parse_listening_ports
from paths import BENCH_RESULTS_DIR

logger = logging.getLogger(__name__)

EXE_NAME = "IvyBells.exe"
LINK_PATH = r"Microsoft\Windows\Start Menu\Programs\IvyBells.lnk"


def _folder_bytes(folder: Path) -> int:
    return sum(p.stat().st_size for p in folder.rglob("*") if p.is_file() and not p.is_symlink())


def _link_target(link: Path) -> str:
    script = f"(New-Object -ComObject WScript.Shell).CreateShortcut('{link}').TargetPath"
    return run_quiet(["powershell", "-NoProfile", "-Command", script]).strip()


def _open_from_menu(link: Path, open_limit_s: float, settle_s: float) -> dict:
    """Abre el acceso, espera la API y cierra la ventana; devuelve las cifras."""
    pythons_before = image_pids("python.exe")
    windows_before = image_pids(EXE_NAME)
    os.startfile(link)

    def api_listening() -> bool:
        new = image_pids("python.exe") - pythons_before
        ports = parse_listening_ports(run_quiet(["netstat", "-ano", "-p", "TCP"]))
        return any(pid in ports for pid in new)

    api_s = wait_for(api_listening, open_limit_s)
    started = image_pids("python.exe") - pythons_before
    windows = image_pids(EXE_NAME) - windows_before
    time.sleep(settle_s)
    for pid in windows:
        run_quiet(["taskkill", "/PID", str(pid)])
    gone_s = wait_for(lambda: not (image_pids("python.exe") & started), GONE_LIMIT_S)
    left = image_pids("python.exe") & started
    for pid in image_pids(EXE_NAME) & windows:
        run_quiet(["taskkill", "/F", "/PID", str(pid)])
    return {
        "api_s": api_s,
        "windows": len(windows),
        "pythons": len(started),
        "gone_s": gone_s,
        "left": len(left),
    }


def run_install(args: argparse.Namespace) -> int:
    clone = Path(args.clone).resolve()
    script = clone / "install.ps1"
    if not script.exists():
        logger.error("Falta %s", script)
        return 1
    command = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)]
    if args.exe:
        command += ["-Exe", str(Path(args.exe).resolve())]
    if args.python:
        command += ["-Python", args.python]
    logger.info("Instalando en %s", clone)
    started = time.perf_counter()
    result = subprocess.run(command, cwd=clone, capture_output=True, check=False)
    install_s = time.perf_counter() - started
    output = (result.stdout + result.stderr).decode("oem", "replace")
    logger.info("install.ps1 salió con %d en %.0f s", result.returncode, install_s)

    total = _folder_bytes(clone)
    venv = _folder_bytes(clone / ".venv")
    link = Path(os.environ["APPDATA"]) / LINK_PATH
    window = clone / "desktop" / "bin" / EXE_NAME
    target = _link_target(link) if link.exists() else ""
    opened = _open_from_menu(link, args.open_limit, args.settle) if link.exists() else {}
    checks = {
        "install.ps1 sale con 0": result.returncode == 0,
        "el acceso del menú Inicio apunta al exe del clon": Path(target or ".") == window,
        "la API abre desde el acceso": opened.get("api_s") is not None,
        "0 Python sueltos al cerrar con la X": opened.get("left", 1) == 0,
    }
    stamp = datetime.now()
    BENCH_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    log = BENCH_RESULTS_DIR / f"{stamp:%Y-%m-%d}_w11_instalador.log"
    log.write_text(output, encoding="utf-8")
    out = log.with_suffix(".md")
    python = next(
        (line[8:].strip() for line in output.splitlines() if line.startswith("Python: ")), "-"
    )
    figures = {
        "install_s": install_s,
        "total": total,
        "venv": venv,
        "exe": bool(args.exe),
        "python": python,
    }
    out.write_text(_report(stamp, figures, opened, checks), encoding="utf-8")
    logger.info("Resultado en %s", out)
    return 0 if all(checks.values()) else 1


def _report(stamp: datetime, figures: dict, opened: dict, checks: dict[str, bool]) -> str:
    gb = 1024**3
    source = "`-Exe` (artefacto del CI)" if figures["exe"] else "release de GitHub (SHA-256)"
    api = opened.get("api_s")
    gone = opened.get("gone_s")
    lines = [
        f"# Instalador en la VM win11 ({stamp:%Y-%m-%d %H:%M})",
        "",
        f"- Windows {platform.version()}, {os.cpu_count()} CPU lógicas; sin GPU.",
        f"- Ventana desde: {source}. Salida completa en el `.log` del mismo nombre.",
        f"- Python elegido por `install.ps1`: `{figures['python']}`.",
        "",
        "| Medida | Valor |",
        "|---|---|",
        f"| `install.ps1` (s) | {figures['install_s']:.0f} |",
        f"| Carpeta (GB) | {figures['total'] / gb:.2f} |",
        f"| `.venv` (GB) | {figures['venv'] / gb:.2f} |",
        f"| API desde el acceso (s) | {'-' if api is None else f'{api:.1f}'} |",
        f"| Ventanas / Python nuevos | {opened.get('windows', 0)} / {opened.get('pythons', 0)} |",
        f"| Python fuera tras la X (s) | {'-' if gone is None else f'{gone:.2f}'} |",
        f"| Python sueltos | {opened.get('left', '-')} |",
        "",
        "## Criterio (FC.7)",
        "",
        *[f"- {label}: {'SI' if ok else 'NO'}" for label, ok in checks.items()],
        "",
        "No cuenta el modelo de Whisper (1,6 GB en la caché de Hugging Face, la primera vez).",
        "",
    ]
    return "\n".join(lines)


def add_install_parser(commands) -> None:
    install = commands.add_parser("install", help="install.ps1 en un clon y la ventana del menú")
    install.add_argument("--clone", required=True, help="carpeta del clon limpio")
    install.add_argument("--exe", default="", help="IvyBells.exe ya bajado (si no, el release)")
    install.add_argument("--python", default="", help="Python para el .venv (-Python)")
    install.add_argument("--open-limit", type=float, default=90.0, help="espera de la API (s)")
    install.add_argument("--settle", type=float, default=3.0, help="ventana abierta (s)")
