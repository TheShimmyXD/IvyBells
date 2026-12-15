# Instalador en la VM win11 (2026-12-14 23:50)

- Windows 10.0.26200, 2 CPU lógicas; sin GPU.
- Ventana desde: `-Exe` (artefacto del CI 49465047787, `e5ecba9`). Salida en el `.log` del mismo nombre (fuera de Git), sin las líneas de descarga.
- Clon limpio: `git archive` de `e5ecba9` (la VM no tiene git) en `%USERPROFILE%\ivybells_w11\clon`; pip sin caché (`PIP_NO_CACHE_DIR=1`). `py -3` eligió Python 3.13 aunque `python` es 3.12.

| Medida | Valor |
|---|---|
| `install.ps1` (s) | 157 |
| Carpeta (GB) | 2.24 |
| `.venv` (GB) | 2.23 |
| API desde el acceso (s) | 4.7 |
| Ventanas / Python nuevos | 1 / 2 |
| Python fuera tras la X (s) | 0.31 |
| Python sueltos | 0 |

## Criterio (FC.7)

- install.ps1 sale con 0: SI
- el acceso del menú Inicio apunta al exe del clon: SI
- la API abre desde el acceso: SI
- 0 Python sueltos al cerrar con la X: SI

No cuenta el modelo de Whisper (1,6 GB en la caché de Hugging Face, la primera vez).
