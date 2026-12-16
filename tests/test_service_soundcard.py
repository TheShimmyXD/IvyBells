from __future__ import annotations

import struct
import sys
from types import SimpleNamespace

import pytest

from services.service_soundcard import patch_propvariant, propvariant_size

# Tamaños de soundcard 0.4.6 en 64 bits: el PROPVARIANT declarado y su variante con BLOB.
SIZES = {"PROPVARIANT": 16, "BLOB_PROPVARIANT": 24}


class _Ffi:
    def __init__(self) -> None:
        self.moves: list[tuple[str, bytes, int]] = []

    def sizeof(self, name: str) -> int:
        return SIZES[name]

    def cast(self, ctype: str, value: object) -> str:
        return f"{ctype}({value})"

    def memmove(self, dest: str, src: bytes, size: int) -> None:
        self.moves.append((dest, src, size))


class _Ole32:
    def __init__(self) -> None:
        self.allocations: list[int] = []

    def CoTaskMemAlloc(self, size: int) -> str:
        self.allocations.append(size)
        return "mem"


def _mediafoundation() -> SimpleNamespace:
    class _PropVariant:
        def __init__(self) -> None:
            self.ptr = "reserva de 16 bytes"

    return SimpleNamespace(_PropVariant=_PropVariant, _ffi=_Ffi(), _ole32=_Ole32())


def test_size_is_the_blob_variant_when_it_is_larger():
    assert propvariant_size(_Ffi()) == 24


def test_patched_propvariant_reserves_the_real_size_in_zeros():
    mf = _mediafoundation()
    patch_propvariant(mf)
    variant = mf._PropVariant()
    assert mf._ole32.allocations == [24]
    assert mf._ffi.moves == [("char *(mem)", bytes(24), 24)]
    assert variant.ptr == "PROPVARIANT *(char *(mem))"


def test_patch_is_idempotent():
    mf = _mediafoundation()
    patch_propvariant(mf)
    init = mf._PropVariant.__init__
    patch_propvariant(mf)
    assert mf._PropVariant.__init__ is init


@pytest.mark.skipif(sys.platform != "win32", reason="soundcard solo se instala en Windows")
def test_real_soundcard_gets_the_64_bit_size():
    from services.service_soundcard import load_soundcard

    load_soundcard()
    from soundcard import mediafoundation

    expected = 24 if struct.calcsize("P") == 8 else 16
    assert propvariant_size(mediafoundation._ffi) == expected
    assert mediafoundation._PropVariant.ivybells_patched
