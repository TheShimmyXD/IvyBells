"""Contrato del motor de transcripción en vivo, independiente de Whisper y la GPU."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

import numpy as np

# Modelo y precisión por defecto de la escucha: turbo en int8 (FP16 es más lento en la 1660).
DEFAULT_MODEL = "large-v3-turbo"
COMPUTE_TYPE = "int8"


@dataclass(frozen=True, slots=True)
class TranscriptEvent:
    """
    Texto de una frase de una fuente ("ellos" o "tu").

    Un evento provisional trae la hipótesis actual completa (`stable_words` dice cuántas
    palabras iniciales ya no cambian); el final trae la frase cerrada. Los tiempos son
    segundos desde que empezó el flujo de esa fuente.
    """

    source: str
    is_final: bool
    text: str
    start_s: float
    end_s: float
    stable_words: int = 0


EventCallback = Callable[[TranscriptEvent], None]


class TranscriptionEngine(Protocol):
    """Motor en vivo: recibe audio por fuente y avisa con eventos provisionales y finales."""

    # Dónde corre tras `start`: `cuda` o `cpu` (vacío si el motor no lo distingue).
    device: str

    def start(self) -> None:
        """Prepara el motor (carga el modelo) antes del primer `feed`."""

    def feed(self, source: str, samples: np.ndarray) -> None:
        """Entrega audio float32 mono de 16 kHz de una fuente, en el orden en que llegó."""

    def end_source(self, source: str) -> None:
        """Cierra la frase abierta de una fuente (emite su final); las demás siguen igual."""

    def skip(self, source: str, num_samples: int) -> None:
        """Avanza el reloj de una fuente por audio que no se entregó (su canal estuvo cerrado)."""

    def stop(self) -> None:
        """Cierra las frases abiertas (emite sus finales) y libera el motor."""
