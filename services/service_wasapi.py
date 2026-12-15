"""
Fuentes y captura en Windows con `soundcard` (WASAPI, puro Python, sin administrador).

"Ellos" es el loopback de un parlante (lo que suena); "Tú", un micrófono. El dispositivo
se elige por su nombre visible: nunca se cambia el predeterminado del sistema. La captura
entrega lo mismo que `parec`: bloques de 100 ms de PCM de 16 bits a 16 kHz, mono.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from typing import Any

import numpy as np

from domain.audio.silence_clock import SilenceClock
from services.service_capture import (
    BLOCK_S,
    SAMPLE_RATE,
    STOP_TIMEOUT_S,
    BlockCallback,
    pcm16_to_float32,
)
from services.service_pipewire import AudioSource, CaptureSources, SourceChoices

logger = logging.getLogger(__name__)

# Fuentes que se graban del loopback de un parlante; las demás, de un micrófono.
LOOPBACK_SOURCES = frozenset({"ellos"})
DRIVER = "wasapi"
BLOCK_SAMPLES = int(BLOCK_S * SAMPLE_RATE)


def _soundcard() -> Any:
    # Import tardío: `soundcard` solo se instala en Windows.
    import soundcard

    return soundcard


def _describe(device: Any) -> dict[str, Any]:
    try:
        channels = int(device.channels)
    except (RuntimeError, AssertionError):
        channels = None
    return {"id": device.id, "name": device.name, "channels": channels}


def _default_name(read: Callable[[], Any]) -> str | None:
    try:
        return read().name
    except (RuntimeError, IndexError):
        return None


def dump_devices(backend: Any = None) -> dict[str, Any]:
    """Parlantes, micrófonos y los predeterminados, tal como los ve `soundcard`."""
    sc = backend or _soundcard()
    return {
        "speakers": [_describe(device) for device in sc.all_speakers()],
        "microphones": [_describe(device) for device in sc.all_microphones()],
        "default_speaker": _default_name(sc.default_speaker),
        "default_microphone": _default_name(sc.default_microphone),
    }


def _sources(devices: list[dict[str, Any]], state: str) -> list[AudioSource]:
    return [
        AudioSource(
            index=index,
            name=device["name"],
            driver=DRIVER,
            sample_format="float32le",
            state=state,
        )
        for index, device in enumerate(devices)
    ]


def _pick(sources: list[AudioSource], name: str | None, kind: str) -> AudioSource | None:
    chosen = next((source for source in sources if source.name == name), None)
    if chosen is None and sources:
        chosen = sources[0]
        logger.warning("No hay %s predeterminado; se usa %s", kind, chosen.name)
    return chosen


def choices_from_dump(dump: dict[str, Any]) -> SourceChoices:
    """Convierte la lista de `dump_devices` en las mismas opciones que da PipeWire."""
    monitors = _sources(dump.get("speakers", []), "loopback")
    inputs = _sources(dump.get("microphones", []), "input")
    selected = CaptureSources(
        monitor=_pick(monitors, dump.get("default_speaker"), "parlante"),
        microphone=_pick(inputs, dump.get("default_microphone"), "micrófono"),
    )
    return SourceChoices(monitors=monitors, inputs=inputs, selected=selected)


def read_source_choices(backend: Any = None) -> SourceChoices:
    """Consulta WASAPI una vez: las fuentes por tipo y las elegidas por defecto."""
    try:
        dump = dump_devices(backend)
    except (OSError, RuntimeError) as exc:
        logger.error("No se pudo consultar WASAPI: %s", exc)
        return SourceChoices([], [], CaptureSources(monitor=None, microphone=None))
    return choices_from_dump(dump)


def find_microphone(backend: Any, name: str, loopback: bool) -> Any:
    """El micrófono (o el loopback del parlante) con ese nombre visible exacto."""
    for device in backend.all_microphones(include_loopback=loopback):
        if device.name == name and bool(getattr(device, "isloopback", False)) == loopback:
            return device
    kind = "parlante" if loopback else "micrófono"
    raise LookupError(f"No hay un {kind} llamado {name!r}")


def to_pcm16_grid(samples: np.ndarray) -> np.ndarray:
    """float32 de WASAPI a la rejilla de 16 bits: los mismos valores que daría `parec`."""
    pcm = np.clip(np.round(samples * 32768.0), -32768, 32767).astype("<i2")
    return pcm16_to_float32(pcm.tobytes())


class WasapiCapture:
    """
    Lee un dispositivo en un hilo propio y entrega bloques de 100 ms a `on_block`.

    Misma interfaz que `AudioCapture`. Donde WASAPI no manda paquetes (silencio), el reloj
    rellena con ceros para que el audio entregado vaya al ritmo del tiempo real.
    """

    def __init__(
        self,
        source: str,
        device: str,
        on_block: BlockCallback,
        backend: Any = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.source = source
        self.device = device
        self._on_block = on_block
        self._backend = backend
        self._clock = clock
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self.silence = SilenceClock(SAMPLE_RATE)
        self.emitted_samples = 0

    def start(self) -> None:
        self._thread = threading.Thread(
            target=self._read_loop, name=f"capture-{self.source}", daemon=True
        )
        self._thread.start()
        logger.info("Capturando %s desde %s (WASAPI)", self.source, self.device)

    @property
    def is_alive(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=STOP_TIMEOUT_S)

    def _read_loop(self) -> None:
        try:
            backend = self._backend or _soundcard()
            loopback = self.source in LOOPBACK_SOURCES
            device = find_microphone(backend, self.device, loopback)
            with device.recorder(samplerate=SAMPLE_RATE, channels=1) as recorder:
                self._pump(recorder)
        except Exception:
            logger.exception("La captura WASAPI de %s se detuvo", self.device)

    def _pump(self, recorder: Any) -> None:
        start = self._clock()
        pending = np.zeros(0, dtype=np.float32)
        while not self._stop_event.is_set():
            # Sin numframes: lo que haya ya; soundcard espera como mucho unos 40 ms.
            samples = to_pcm16_grid(np.asarray(recorder.record(numframes=None)).reshape(-1))
            # El silencio va antes de lo recién llegado: es el hueco que lo precedió.
            elapsed = self._clock() - start - len(samples) / SAMPLE_RATE
            zeros = np.zeros(self.silence.missing(elapsed), dtype=np.float32)
            self.silence.add(len(samples))
            pending = np.concatenate([pending, zeros, samples])
            while len(pending) >= BLOCK_SAMPLES:
                block, pending = pending[:BLOCK_SAMPLES], pending[BLOCK_SAMPLES:]
                self.emitted_samples += len(block)
                self._on_block(self.source, block)
