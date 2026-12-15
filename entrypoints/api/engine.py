"""
Rutas del motor elegido (pestaña Motor de Configuración): local o remoto, dirección, puerto y
token, y la prueba de conexión con el servidor del motor.

`POST /api/engine/probe` es una ruta síncrona: FastAPI la corre en un hilo, así la espera del
servidor (hasta 20 s) no frena los eventos de la escucha.
"""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.engine import EngineOptions, ProbeResult
from domain.transcription.remote_settings import RemoteEngineConfig


class EngineRequest(BaseModel):
    enabled: bool
    host: str = Field(max_length=253)
    port: int = Field(ge=1, le=65535)
    token: str = Field(max_length=200)


def engine_data(config: RemoteEngineConfig) -> dict:
    return {
        "enabled": config.enabled,
        "host": config.host,
        "port": config.port,
        "token": config.token,
        "usable": config.is_usable,
    }


def probe_data(result: ProbeResult) -> dict:
    return {
        "ok": result.ok,
        "text": result.text,
        "elapsed_ms": result.elapsed_ms,
        "device": result.device,
    }


def engine_router(engine: EngineOptions) -> APIRouter:
    router = APIRouter()

    @router.get("/api/engine")
    async def get_engine() -> dict:
        return engine_data(engine.config)

    @router.post("/api/engine")
    async def set_engine(body: EngineRequest) -> dict:
        return engine_data(engine.update(body.enabled, body.host, body.port, body.token))

    @router.post("/api/engine/probe")
    def probe() -> dict:
        return probe_data(engine.probe())

    return router
