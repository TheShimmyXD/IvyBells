# Motor remoto desde la VM win11 (2026-12-15 11:41)

Orden: `python -m bench.bench_windows remote --wav f11b_sonido.wav --repeat 2 --model large-v3-turbo` (`bench/bench_windows_remote.py`).

- 2026-12-15 11:35:09,180 INFO     services.service_remote_engine: Motor remoto en 192.168.122.1:47615 listo (cuda)
- Listo para escuchar a los 3.0 s; cola 30 s; salida 0.
- Transcripción: `transcripciones/2026-12-15_1135.md`.

## Latencia final (pie de la transcripción)

| Canal | Frases | Mediana (s) | p90 (s) |
|---|---|---|---|
| Ellos | 34 | 1.9 | 4.5 |
| Tú | 36 | 2.8 | 4.8 |

## Criterio (FC.8)

- la escucha va al motor remoto: SI
- sin aviso de CPU: SI
- Ellos con 20 frases o más: SI
