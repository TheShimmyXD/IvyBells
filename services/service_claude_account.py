"""
Cuentas de Claude Code: en qué carpeta de sesión vive cada una y si tiene la sesión iniciada.

Se guarda solo el correo; la carpeta se deriva: si existe la propia de ese correo (se crea
al preparar su inicio de sesión), se usa esa; si no, la de siempre (`~/.claude`, sin
variable). Nunca se leen ni se copian credenciales: el estado sale de `claude auth status`.
"""

from __future__ import annotations

import logging
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

from domain.claude.claude_account import AccountStatus, account_slug, parse_status
from paths import CLAUDE_ACCOUNTS_DIR
from services.service_process import group_kwargs, resolve_executable

logger = logging.getLogger(__name__)

STATUS_TIMEOUT_S = 15
# Lo que PowerShell lee como una sola palabra sin comillas.
_POWERSHELL_PLAIN = re.compile(r"[\w@.:\\/-]+")


def config_dir_for(account: str, base: Path = CLAUDE_ACCOUNTS_DIR) -> Path | None:
    """La carpeta de sesión propia de la cuenta, o None para la sesión de siempre."""
    if not account:
        return None
    folder = base / account_slug(account)
    return folder if folder.is_dir() else None


def prepare_account_dir(account: str, base: Path = CLAUDE_ACCOUNTS_DIR) -> Path:
    """Crea la carpeta de sesión de la cuenta (vacía hasta que el autor inicie sesión)."""
    folder = base / account_slug(account)
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def claude_env(config_dir: Path | None) -> dict[str, str] | None:
    """Entorno para la CLI con la carpeta de la cuenta; None hereda el de siempre."""
    if config_dir is None:
        return None
    return {**os.environ, "CLAUDE_CONFIG_DIR": str(config_dir)}


def read_status(executable: str, config_dir: Path | None) -> AccountStatus:
    """Corre `claude auth status --json` para esa carpeta (sin sesión sale con código 1)."""
    try:
        completed = subprocess.run(
            [resolve_executable(executable), "auth", "status", "--json"],
            env=claude_env(config_dir),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=STATUS_TIMEOUT_S,
            # Sin ventana de consola en Windows.
            **group_kwargs(),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        logger.warning("No se pudo leer el estado de la cuenta: %s", exc)
        return AccountStatus(False, error=f"no se pudo ejecutar '{executable}'")
    status = parse_status(completed.stdout)
    logger.info(
        "Cuenta de Claude: sesión %s, plan %s",
        "iniciada" if status.logged_in else "sin iniciar",
        status.plan or "-",
    )
    return status


def login_command(
    executable: str, account: str, config_dir: Path | None, platform: str = sys.platform
) -> str:
    """
    La orden para copiar en una terminal: abre el navegador y pide pegar un código.

    En Windows va en la sintaxis de PowerShell, la terminal por omisión de Windows 11.
    """
    parts = [executable, "auth", "login"]
    if account:
        parts += ["--email", account]
    if platform == "win32":
        return _powershell_login(parts, config_dir)
    line = " ".join(shlex.quote(part) for part in parts)
    if config_dir is None:
        return line
    return f"CLAUDE_CONFIG_DIR={shlex.quote(str(config_dir))} {line}"


def _powershell_login(parts: list[str], config_dir: Path | None) -> str:
    quoted = [_powershell_quote(part) for part in parts]
    # Un ejecutable entre comillas es un texto para PowerShell: se llama con &.
    line = ("& " if quoted[0] != parts[0] else "") + " ".join(quoted)
    if config_dir is None:
        return line
    return f"$env:CLAUDE_CONFIG_DIR={_powershell_quote(str(config_dir), always=True)}; {line}"


def _powershell_quote(text: str, always: bool = False) -> str:
    """Comillas simples de PowerShell (la comilla se dobla); sin ellas si no hacen falta."""
    if not always and _POWERSHELL_PLAIN.fullmatch(text):
        return text
    return "'" + text.replace("'", "''") + "'"
