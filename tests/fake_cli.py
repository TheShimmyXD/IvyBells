"""CLI falsa para las pruebas: un script de Python que se lanza como un ejecutable.

En Linux es un archivo con shebang y permiso de ejecución. Windows no lee el shebang
(WinError 193), así que ahí el ejecutable es un .cmd que llama al Python de la prueba
con el script al lado. Escribe en UTF-8 como la CLI real (Node); el Python de Windows
escribiria en cp1252 hacia una tuberia.
"""

from __future__ import annotations

import sys
from pathlib import Path

_UTF8 = "import sys\nsys.stdout.reconfigure(encoding='utf-8')\nsys.stderr.reconfigure(encoding='utf-8')\n"


def write_fake_cli(path: Path, code: str) -> str:
    """Escribe la CLI falsa en `path` (sin extensión) y devuelve la ruta a ejecutar."""
    code = _UTF8 + code
    if sys.platform == "win32":
        script = path.with_suffix(".py")
        script.write_text(code, encoding="utf-8")
        launcher = path.with_suffix(".cmd")
        launcher.write_text(f'@"{sys.executable}" "{script}" %*\r\n', encoding="utf-8")
        return str(launcher)
    path.write_text(f"#!{sys.executable}\n{code}", encoding="utf-8")
    path.chmod(0o755)
    return str(path)
