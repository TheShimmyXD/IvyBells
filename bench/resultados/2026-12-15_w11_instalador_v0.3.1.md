# Instalador en la VM win11 (2026-12-15 07:53)

- Windows 10.0.26200, 2 CPU lógicas; sin GPU.
- Ventana desde: `-Exe` (artefacto del CI 49542732283, SHA-256 comprobado). Salida en la VM, fuera de Git.
- Clon limpio: `git archive` de `700e7e2` (v0.3.1 antes del tag), sin caché de pip; Python 3.12.10 con `--python`.
- Python elegido por `install.ps1`: `C:\Program Files\Python312\python.exe`.

| Medida | Valor |
|---|---|
| `install.ps1` (s) | 149 |
| Carpeta (GB) | 2.24 |
| `.venv` (GB) | 2.23 |
| API desde el acceso (s) | 6.0 |
| Ventanas / Python nuevos | 1 / 2 |
| Python fuera tras la X (s) | 0.56 |
| Python sueltos | 0 |

## Criterio (FC.7)

- install.ps1 sale con 0: SI
- el acceso del menú Inicio apunta al exe del clon: SI
- la API abre desde el acceso: SI
- 0 Python sueltos al cerrar con la X: SI

No cuenta el modelo de Whisper (1,6 GB en la caché de Hugging Face, la primera vez).
