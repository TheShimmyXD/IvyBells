"""
Motor de la escucha elegido en Configuración: el local (Whisper en esta máquina) o el remoto
(el servidor de `main.py --servidor-motor` en otra máquina con GPU).

`EngineOptions` lee y guarda la clave `remote_engine` de los ajustes y prueba la conexión:
saluda al servidor con el modelo de la próxima escucha, espera READY y cierra. El cambio
rige desde la próxima escucha (la fábrica del motor lee los ajustes al iniciar cada una).
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass

from app.background import ignore
from domain.transcription.engine import COMPUTE_TYPE, DEFAULT_MODEL
from domain.transcription.remote_settings import RemoteEngineConfig

logger = logging.getLogger(__name__)

SETTINGS_KEY = "remote_engine"


@dataclass(frozen=True, slots=True)
class ProbeResult:
    """Lo que respondió el servidor: listo (con su dispositivo y lo que tardó) o el motivo."""

    ok: bool
    text: str
    elapsed_ms: int | None = None
    device: str = ""


# (ajustes, modelo, precisión) -> dispositivo del servidor; lanza si no responde bien.
Greeter = Callable[[RemoteEngineConfig, str, str], str]


def greet_server(config: RemoteEngineConfig, model: str, compute_type: str) -> str:
    """Abre una sesión con el servidor y la cierra sin mandar audio."""
    from services.service_remote_engine import RemoteEngine

    engine = RemoteEngine(ignore, config.host, config.port, config.token, model, compute_type)
    engine.start()
    try:
        return engine.device
    finally:
        engine.stop()


class EngineOptions:
    """
    Lee y guarda el motor elegido; `probe` bloquea hasta 20 s (conexión y READY), así que la
    llama una ruta que corre en un hilo, nunca el bucle de la API.
    """

    def __init__(
        self,
        current: Callable[[], RemoteEngineConfig],
        remember: Callable[[str, object], object] | None = None,
        live_model: Callable[[], str] = lambda: DEFAULT_MODEL,
        greet: Greeter = greet_server,
    ) -> None:
        self._current = current
        self._remember = remember
        self._live_model = live_model
        self._greet = greet

    @property
    def config(self) -> RemoteEngineConfig:
        return self._current()

    def update(self, enabled: bool, host: str, port: int, token: str) -> RemoteEngineConfig:
        """Guarda lo elegido (normalizado como al leer el archivo) y lo devuelve."""
        config = RemoteEngineConfig.from_dict(
            {"enabled": enabled, "host": host, "port": port, "token": token}
        )
        if config != self._current() and self._remember is not None:
            self._remember(SETTINGS_KEY, config)
        return config

    def probe(self) -> ProbeResult:
        config = self._current()
        if not config.token:
            return ProbeResult(False, "Falta el token que imprime el servidor al arrancar.")
        model = self._live_model()
        began = time.perf_counter()
        try:
            device = self._greet(config, model, COMPUTE_TYPE)
        except Exception as exc:
            # Cualquier fallo (red, token, ocupado, otro modelo) se muestra en la pestaña.
            logger.warning("Prueba del motor remoto: %s", exc)
            message = str(exc)
            return ProbeResult(False, message[:1].upper() + message[1:])
        elapsed = round((time.perf_counter() - began) * 1000)
        where = f" en {device}" if device else ""
        return ProbeResult(
            True, f"Responde: {model}{where}, listo en {elapsed} ms.", elapsed, device
        )
