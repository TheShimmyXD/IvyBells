"""Ningun par de archivos de `web/src` difiere solo en mayusculas.

En Windows el disco no distingue mayusculas: con `Conversation.tsx` y `conversation.ts` en la
misma carpeta, `import "./Conversation"` cae en el `.ts` y la compilacion de la ventana falla.
En Linux pasa sin aviso; esta prueba lo atrapa antes del runner de Windows.
"""

import re
from collections import defaultdict
from pathlib import Path

WEB_SRC = Path(__file__).resolve().parent.parent / "web" / "src"
# Lo que TypeScript prueba al resolver `./nombre`: la extension y `.test` no cuentan.
MODULE_SUFFIX = re.compile(r"(\.test)?\.(ts|tsx)$")


def test_no_two_modules_differ_only_in_case():
    groups: dict[tuple[Path, str], set[str]] = defaultdict(set)
    for path in WEB_SRC.rglob("*"):
        if path.is_file() and MODULE_SUFFIX.search(path.name):
            stem = MODULE_SUFFIX.sub("", path.name)
            groups[(path.parent, stem.lower())].add(stem)
    clashes = {
        f"{folder.relative_to(WEB_SRC)}/{key}": sorted(stems)
        for (folder, key), stems in groups.items()
        if len(stems) > 1
    }
    assert not clashes, clashes
