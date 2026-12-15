"""
IvyBells sobre el paquete común: cómo pide el motor y qué expone de la GPU (sin GPU).

La carga de cuBLAS y cuDNN, la elección del dispositivo y nvidia-smi se prueban en el
paquete; aquí solo lo que IvyBells le pasa.
"""

from __future__ import annotations

import transcripcion_local

from services import service_gpu, service_whisper


def test_load_engine_asks_auto_device_by_default(monkeypatch):
    seen: list[transcripcion_local.EngineConfig] = []
    monkeypatch.setattr(service_whisper, "_load_engine", seen.append)

    service_whisper.load_engine("large-v3-turbo", "int8")

    assert seen == [
        transcripcion_local.EngineConfig(model="large-v3-turbo", device="auto", compute_type="int8")
    ]


def test_load_engine_can_require_the_gpu(monkeypatch):
    seen: list[transcripcion_local.EngineConfig] = []
    monkeypatch.setattr(service_whisper, "_load_engine", seen.append)

    service_whisper.load_engine("small", "int8_float16", device="cuda")

    assert seen[0].device == "cuda"
    assert seen[0].compute_type == "int8_float16"


def test_gpu_queries_come_from_the_package():
    assert service_gpu.VramSampler is transcripcion_local.VramSampler
    assert service_gpu.gpu_identity is transcripcion_local.gpu_identity
    assert service_gpu.memory_used_mib is transcripcion_local.memory_used_mib
