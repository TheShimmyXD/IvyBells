from __future__ import annotations

import argparse
import logging
import sys

from domain.transcription.engine import COMPUTE_TYPE, DEFAULT_MODEL
from domain.transcription.remote_settings import DEFAULT_REMOTE_HOST, DEFAULT_REMOTE_PORT
from logging_config import setup_logging

logger = logging.getLogger(__name__)


def list_sources() -> None:
    """Muestra en el log las dos fuentes de captura que encuentra el sistema de audio."""
    from services.service_audio import read_source_choices

    capture = read_source_choices().selected
    logger.info("Lo que suena: %s", capture.monitor.name if capture.monitor else "no encontrada")
    logger.info(
        "Micrófono:    %s", capture.microphone.name if capture.microphone else "no encontrado"
    )


def install_launcher() -> None:
    """Deja IvyBells en el menú de aplicaciones con su logo."""
    from paths import DESKTOP_SRC, LOGO_PNG, ROOT
    from services.service_desktop import binary_name
    from services.service_launcher import install_launcher as write_launcher

    python = ROOT / ".venv" / "bin" / "python"
    write_launcher(ROOT, python, LOGO_PNG, window_class=binary_name(DESKTOP_SRC))


def open_desktop_window() -> int:
    """Abre la ventana de Tauri; ella lanza la API (``main.py --api``) por su cuenta."""
    from paths import DESKTOP_SRC, ROOT
    from services.service_desktop import open_window, release_binary

    return open_window(release_binary(DESKTOP_SRC), ROOT)


def main() -> None:
    parser = argparse.ArgumentParser(description="IvyBells")
    parser.add_argument("--fuentes", action="store_true", help="lista las fuentes de audio y sale")
    parser.add_argument("--cli", action="store_true", help="transcribe en vivo en la consola")
    parser.add_argument("--api", action="store_true", help="API local para la ventana de Tauri")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="modelo de faster-whisper")
    parser.add_argument("--compute-type", default=COMPUTE_TYPE, help="int8, int8_float16 o float16")
    parser.add_argument(
        "--install-launcher", action="store_true", help="crea el acceso en el menú y sale"
    )
    parser.add_argument(
        "--servidor-motor",
        action="store_true",
        help="sirve el motor de esta GPU a una app remota (por ejemplo, la de la máquina virtual)",
    )
    parser.add_argument("--host", default=DEFAULT_REMOTE_HOST, help="dirección del servidor")
    parser.add_argument("--port", type=int, default=DEFAULT_REMOTE_PORT, help="puerto del servidor")
    args = parser.parse_args()

    if args.cli or args.api or args.servidor_motor:
        # cuBLAS y cuDNN al alcance del motor: en Linux relanza con LD_LIBRARY_PATH.
        from services.service_whisper import prepare_cuda_libraries

        prepare_cuda_libraries("main")
    setup_logging()
    if args.install_launcher:
        install_launcher()
        return
    if args.fuentes:
        list_sources()
        return
    if args.api:
        from entrypoints.api.run import run_api

        sys.exit(run_api())
    if args.servidor_motor:
        from entrypoints.cli.engine_server import run_engine_server

        sys.exit(run_engine_server(args.model, args.compute_type, args.host, args.port))
    if args.cli:
        from entrypoints.cli.live import run_cli

        sys.exit(run_cli(args.model, args.compute_type))
    sys.exit(open_desktop_window())


if __name__ == "__main__":
    main()
