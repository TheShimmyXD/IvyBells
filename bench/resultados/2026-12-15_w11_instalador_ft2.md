# Instalador en la VM win11 (2026-12-15 10:19)

> FT.2: clon de `6188fbc` (IvyBells con el paquete común `servicio-transcripcion-local` 0.1.0, que `install.ps1` baja del release con su SHA-256). Antes se borró `ivybells_w11\clon` (disco lleno, 0,53 GB libres; autor, 2026-12-15).

- Windows 10.0.26200, 2 CPU lógicas; sin GPU.
- Ventana desde: release de GitHub (SHA-256). Salida completa en el `.log` del mismo nombre.
- Python elegido por `install.ps1`: `C:\Program Files\Python312\python.exe`.

| Medida | Valor |
|---|---|
| `install.ps1` (s) | 143 |
| Carpeta (GB) | 2.24 |
| `.venv` (GB) | 2.23 |
| API desde el acceso (s) | 3.4 |
| Ventanas / Python nuevos | 1 / 2 |
| Python fuera tras la X (s) | 0.40 |
| Python sueltos | 0 |

## Criterio (FC.7)

- install.ps1 sale con 0: SI
- el acceso del menú Inicio apunta al exe del clon: SI
- la API abre desde el acceso: SI
- 0 Python sueltos al cerrar con la X: SI

No cuenta el modelo de Whisper (1,6 GB en la caché de Hugging Face, la primera vez).
