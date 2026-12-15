"""
Procesos hijos en grupo propio, que se terminan con todo su árbol en Linux y en Windows.

En Linux el hijo abre su propia sesión y se le manda SIGTERM al grupo (SIGKILL si no se
va). En Windows no hay grupos de señales: el hijo va en su propio grupo de procesos y sin
ventana de consola, y se termina con `taskkill /T /F`, que recorre el árbol (la CLI de npm
es un `claude.cmd` que lanza Node).
"""

from __future__ import annotations

import logging
import os
import shutil
import signal
import subprocess
import sys

logger = logging.getLogger(__name__)

_TASKKILL_TIMEOUT_S = 10.0


def group_kwargs(platform: str = sys.platform) -> dict:
    """Argumentos de `Popen` para que el hijo y sus descendientes formen un grupo propio."""
    if platform == "win32":
        flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200)
        flags |= getattr(subprocess, "CREATE_NO_WINDOW", 0x8000000)
        return {"creationflags": flags}
    return {"start_new_session": True}


def resolve_executable(name: str) -> str:
    """
    Ruta del ejecutable según el PATH; si no se encuentra, el nombre tal cual.

    En Windows `Popen(["claude"])` no prueba las extensiones del PATHEXT y no ve el
    `claude.cmd` de npm; `shutil.which` sí. Sin encontrarlo, el error sale al lanzar.
    """
    return shutil.which(name) or name


def terminate_tree(process: subprocess.Popen, grace_s: float) -> None:
    """Termina el proceso y sus descendientes; espera hasta `grace_s` en cada intento."""
    if sys.platform == "win32":
        _taskkill(process, grace_s)
    else:
        _killpg(process, grace_s)


def _killpg(process: subprocess.Popen, grace_s: float) -> None:
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(process.pid, sig)
        except (ProcessLookupError, PermissionError):
            return
        try:
            process.wait(grace_s)
            return
        except subprocess.TimeoutExpired:
            continue


def _taskkill(process: subprocess.Popen, grace_s: float) -> None:
    # Forzado de entrada: una consola oculta no recibe Ctrl+Break de forma fiable.
    try:
        subprocess.run(
            ["taskkill", "/T", "/F", "/PID", str(process.pid)],
            capture_output=True,
            timeout=_TASKKILL_TIMEOUT_S,
            **group_kwargs("win32"),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        logger.warning("taskkill no respondió: %s", exc)
    try:
        process.wait(grace_s)
    except subprocess.TimeoutExpired:
        # Último recurso: al menos el hijo directo.
        process.kill()
