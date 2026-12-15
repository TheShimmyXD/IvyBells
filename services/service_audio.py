"""
Sistema de audio de la plataforma: PipeWire en Linux, WASAPI en Windows.

Es el único lugar que pregunta por el sistema; el resto usa `PlatformCapture` y
`read_source_choices` sin saber cuál hay debajo.
"""

from __future__ import annotations

import sys

from services.service_pipewire import SourceChoices

IS_WINDOWS = sys.platform == "win32"

if IS_WINDOWS:
    from services.service_wasapi import WasapiCapture as PlatformCapture
else:
    from services.service_capture import AudioCapture as PlatformCapture

__all__ = ["IS_WINDOWS", "PlatformCapture", "read_source_choices"]


def read_source_choices() -> SourceChoices:
    """Fuentes por tipo y las elegidas por defecto, del sistema de audio que haya."""
    if IS_WINDOWS:
        from services.service_wasapi import read_source_choices as read
    else:
        from services.service_pipewire import read_source_choices as read
    return read()
