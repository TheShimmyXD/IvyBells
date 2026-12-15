from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

# Raíz del proyecto: la carpeta donde vive este archivo.
ROOT = Path(__file__).resolve().parent

RESOURCES_DIR = ROOT / "resources" / "json"
# Logo en 256 px para el acceso del menú (el mismo del README).
LOGO_PNG = ROOT / "docs" / "logo-light.png"
# Ventana de Tauri: su Cargo.toml y .cargo/config.toml dicen dónde queda el binario.
DESKTOP_SRC = ROOT / "desktop" / "src-tauri"
APP_SETTINGS_JSON = RESOURCES_DIR / "app_settings.json"
# Puerto y token de la API local mientras corre; fuera de Git, permisos 0600.
API_SESSION_JSON = RESOURCES_DIR / "api_session.json"

# Perfiles del agente (rol, tono y datos de la empresa): solo ejemplo.md se versiona.
AGENT_DIR = ROOT / "resources" / "agent"
AGENT_PROFILES_DIR = AGENT_DIR / "perfiles"
# Foto de los archivos de contexto que eligió el autor (nunca se versiona).
AGENT_CONTEXT_FILE = AGENT_DIR / "contexto" / "contexto.md"
# Contextos con nombre: una carpeta por contexto, con los archivos que lee el agente.
AGENT_CONTEXTS_DIR = AGENT_DIR / "contextos"
# Carpeta vacía fuera del proyecto donde corre la CLI de Claude, para que no descubra
# el CLAUDE.md ni las skills de ninguna carpeta padre.
AGENT_WORKDIR = Path(tempfile.gettempdir()) / "ivybells_agent"


def user_data_dir(platform: str = sys.platform) -> Path:
    """Datos del usuario fuera del proyecto: ~/.local/share/ivybells o %LOCALAPPDATA%."""
    if platform == "win32":
        local = os.environ.get("LOCALAPPDATA")
        return (Path(local) if local else Path.home() / "AppData" / "Local") / "ivybells"
    return Path.home() / ".local" / "share" / "ivybells"


# Una carpeta de sesión de Claude Code por cuenta (CLAUDE_CONFIG_DIR), fuera del proyecto.
CLAUDE_ACCOUNTS_DIR = user_data_dir() / "claude"

LOG_DIR = ROOT / "logs"
LOG_FILE = LOG_DIR / "ivybells.log"

# Audio y transcripciones reales: nunca se versionan.
RECORDINGS_DIR = ROOT / "grabaciones"
TRANSCRIPTS_DIR = ROOT / "transcripciones"
BENCH_RESULTS_DIR = ROOT / "bench" / "resultados"
