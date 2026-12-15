"""
`soundcard` con la reserva de PROPVARIANT corregida para Windows de 64 bits.

soundcard 0.4.6 (la última) declara PROPVARIANT con 16 bytes: vt, tres WORD y un
puntero. En 64 bits mide 24, porque el BLOB del formato del dispositivo (cbSize y
pBlobData) ocupa 16 bytes tras la cabecera. Al leer `channels`, Windows escribe 8 bytes
fuera de la reserva y corrompe el heap, y el proceso se cae al azar con 0xc0000005 o
0xc0000374. Se vio en un portátil con Realtek; en la VM no se manifestó. Aquí la reserva
tiene el tamaño real y empieza en cero.
"""

from __future__ import annotations

from typing import Any


def propvariant_size(ffi: Any) -> int:
    """Tamaño real de un PROPVARIANT: el mayor entre el declarado y su variante con BLOB."""
    return max(ffi.sizeof("PROPVARIANT"), ffi.sizeof("BLOB_PROPVARIANT"))


def patch_propvariant(mediafoundation: Any) -> None:
    """Cambia la reserva de `_PropVariant` por una del tamaño real y en cero (idempotente)."""
    variant = mediafoundation._PropVariant
    if getattr(variant, "ivybells_patched", False):
        return
    ffi, ole32 = mediafoundation._ffi, mediafoundation._ole32
    size = propvariant_size(ffi)

    def init(self: Any) -> None:
        raw = ffi.cast("char *", ole32.CoTaskMemAlloc(size))
        ffi.memmove(raw, bytes(size), size)
        self.ptr = ffi.cast("PROPVARIANT *", raw)

    variant.__init__ = init
    variant.ivybells_patched = True


def load_soundcard() -> Any:
    """`soundcard` listo para usar; solo existe en Windows."""
    # Import tardío: `soundcard` solo se instala en Windows.
    import soundcard
    from soundcard import mediafoundation

    patch_propvariant(mediafoundation)
    return soundcard
