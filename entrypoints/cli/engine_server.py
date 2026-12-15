"""Puerta del servidor del motor: `main.py --servidor-motor` en la máquina con la GPU."""

from __future__ import annotations

import logging
import secrets
import sys

from app.wiring import build_engine_server

logger = logging.getLogger(__name__)


def run_engine_server(model: str, compute_type: str, host: str, port: int) -> int:
    """Abre el puerto, carga el modelo e imprime el token; atiende hasta Ctrl+C."""
    token = secrets.token_urlsafe(16)
    server, load = build_engine_server(host, port, token, model, compute_type)
    try:
        bound_host, bound_port = server.bind()
    except OSError as exc:
        logger.error(
            "No se pudo abrir %s:%s (%s). Si es la red de la máquina virtual, enciéndela primero.",
            host,
            port,
            exc,
        )
        return 1
    try:
        logger.info("Cargando %s %s...", model, compute_type)
        device = load()
        # Salida para quien lo corre (no al log: el token no debe quedar en logs/).
        sys.stdout.write(
            f"Motor {model} {compute_type} en {device}, escuchando en {bound_host}:{bound_port}\n"
            f"Token (cópialo en Configuración de la app): {token}\n"
        )
        sys.stdout.flush()
        server.serve_forever()
    except KeyboardInterrupt:
        logger.info("Servidor del motor detenido")
    finally:
        server.close()
    return 0
