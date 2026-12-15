"""
Motor de Whisper de IvyBells sobre el paquete común `transcripcion_local`.

El paquete (servicio-transcripcion-local) carga faster-whisper en la GPU NVIDIA o en la
CPU, transcribe, lee WAV y deja cuBLAS y cuDNN al alcance de CTranslate2; lo comparten
otros proyectos. Aquí solo queda lo propio de IvyBells: la raíz del proyecto para el
relanzamiento con CUDA y cómo se pide el motor (dispositivo automático). Fuera de
`services/` nadie importa el paquete.
"""

from __future__ import annotations

from transcripcion_local import (
    Engine,
    EngineConfig,
    Segment,
    TranscriptionError,
    engine_versions,
    load_audio,
)
from transcripcion_local import load_engine as _load_engine
from transcripcion_local import prepare_cuda_libraries as _prepare_cuda_libraries
from transcripcion_local.cuda import cuda_library_dirs

__all__ = [
    "Engine",
    "Segment",
    "TranscriptionError",
    "cuda_library_dirs",
    "engine_versions",
    "load_audio",
    "load_engine",
    "prepare_cuda_libraries",
]


def prepare_cuda_libraries(module: str) -> None:
    """
    Deja cuBLAS y cuDNN al alcance de CTranslate2 antes de cargar el motor.

    En Windows las añade al proceso; en Linux relanza `python -m <module>` con
    LD_LIBRARY_PATH y la raíz del proyecto en PYTHONPATH, para que el módulo se encuentre
    aunque se arranque desde otra carpeta (el acceso del menú o `python /ruta/main.py`).
    """
    from paths import ROOT

    _prepare_cuda_libraries(module, ROOT)


def load_engine(model_name: str, compute_type: str, device: str = "auto") -> Engine:
    """
    Carga el modelo y devuelve el motor; `engine.device` dice dónde quedó.

    Con "auto" usa la GPU NVIDIA si CTranslate2 la ve y, si no, el procesador (mucho más
    lento; queda en el log). Lanza `TranscriptionError` si no se puede cargar.
    """
    config = EngineConfig(model=model_name, device=device, compute_type=compute_type)
    return _load_engine(config)
