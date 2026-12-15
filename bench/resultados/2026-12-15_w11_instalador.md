# Instalador en la VM win11 (2026-12-15 07:27)

- Windows 10.0.26200, 2 CPU lógicas; sin GPU.
- Ventana desde: release de GitHub (SHA-256). Salida en el `.log` del mismo nombre (fuera de Git).
- Clon limpio: `git archive` de `74c9aae` (v0.3.0 con el arreglo de `os.fchmod`) en `%USERPROFILE%\ivybells_w11\clon`; pip sin caché. Ventana: `IvyBells.exe` del release v0.3.0 (9,5 MB).
- Antes del arreglo, con 3.12 la API no arrancaba: `os.fchmod` no existe en Windows antes de 3.13.
- Python elegido por `install.ps1`: `C:\Program Files\Python312\python.exe`.

| Medida | Valor |
|---|---|
| `install.ps1` (s) | 158 |
| Carpeta (GB) | 2.24 |
| `.venv` (GB) | 2.23 |
| API desde el acceso (s) | 3.1 |
| Ventanas / Python nuevos | 1 / 2 |
| Python fuera tras la X (s) | 0.46 |
| Python sueltos | 0 |

## Criterio (FC.7)

- install.ps1 sale con 0: SI
- el acceso del menú Inicio apunta al exe del clon: SI
- la API abre desde el acceso: SI
- 0 Python sueltos al cerrar con la X: SI

No cuenta el modelo de Whisper (1,6 GB en la caché de Hugging Face, la primera vez).
