"""
Raíz de composición: arma los casos de uso con sus servicios.

Las puertas (la consola y la API) piden aquí un caso de uso ya armado y
nunca crean un servicio por su cuenta.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from pathlib import Path

from app.context import ContextLibrary
from app.live import LiveListening
from app.profiles import ProfileLibrary
from app.settings import ClaudeOptions
from domain.claude.claude_model import ClaudeModelConfig
from domain.transcription.engine import EventCallback, TranscriptionEngine
from domain.transcription.remote_settings import RemoteEngineConfig
from paths import TRANSCRIPTS_DIR
from services.service_engine_server import EngineServer
from services.service_profiles import ProfileStore

Remember = Callable[[str, object], object]


def _whisper_engine(on_event: EventCallback, model: str, compute_type: str) -> TranscriptionEngine:
    # Import diferido: faster-whisper y CUDA solo se cargan al iniciar una escucha.
    from services.service_streaming import create_whisper_engine

    return create_whisper_engine(on_event, model, compute_type)


def engine_factory(
    remote: Callable[[], RemoteEngineConfig],
) -> Callable[[EventCallback, str, str], TranscriptionEngine]:
    """
    Motor de cada escucha: el remoto si está elegido y con token; si no, Whisper local.

    `remote()` se lee al iniciar cada escucha, así un cambio en Configuración rige en la
    siguiente sin reiniciar la app.
    """

    def create(on_event: EventCallback, model: str, compute_type: str) -> TranscriptionEngine:
        config = remote()
        if not config.is_usable:
            return _whisper_engine(on_event, model, compute_type)
        from services.service_remote_engine import RemoteEngine

        return RemoteEngine(on_event, config.host, config.port, config.token, model, compute_type)

    return create


def build_live(
    closed_sources: Iterable[str] = (),
    transcripts_dir: Path = TRANSCRIPTS_DIR,
    remote: Callable[[], RemoteEngineConfig] = RemoteEngineConfig,
) -> LiveListening:
    """La escucha en vivo con el motor elegido (local o remoto) y la captura del sistema."""
    return LiveListening(engine_factory(remote), transcripts_dir, closed_sources)


def build_engine_server(
    host: str, port: int, token: str, model: str, compute_type: str
) -> tuple[EngineServer, Callable[[], str]]:
    """
    El servidor del motor y la función que carga el modelo (una vez, en la GPU si la hay).

    Se separan para abrir el puerto antes de la carga: si la dirección no existe, falla al
    instante y no tras un minuto. La carga devuelve el dispositivo.
    """
    from services.service_streaming import StreamingEngine, load_whisper

    loaded: dict[str, object] = {}

    def session(on_event: EventCallback) -> TranscriptionEngine:
        engine = StreamingEngine(on_event, recognizer=loaded["recognizer"], vad=loaded["vad"])  # type: ignore[arg-type]
        engine.device = str(loaded["device"])
        return engine

    server = EngineServer(host, port, token, session, model, compute_type)

    def load() -> str:
        loaded["recognizer"], loaded["vad"], loaded["device"] = load_whisper(model, compute_type)
        server.device = str(loaded["device"])
        return server.device

    return server, load


def build_claude_options(
    config: ClaudeModelConfig, profile: str, context: str, remember: Remember
) -> ClaudeOptions:
    """
    La configuración de Claude con los perfiles y el contexto recordados.

    `remember(clave, valor)` guarda cada elección en `app_settings.json`.
    """
    store = ProfileStore()
    return ClaudeOptions(
        config,
        lambda claude: remember("claude", claude),
        profiles=ProfileLibrary(store, profile, lambda name: remember("agent_profile", name)),
        context=ContextLibrary(context, lambda name: remember("agent_context", name)),
    )
