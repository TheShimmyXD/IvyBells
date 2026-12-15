# Motor remoto: la VM de Windows transcribe en la GPU del host (2026-12-15)

- Host: sobremesa, NVIDIA GeForce GTX 1660 SUPER, driver 580.196.07; `main.py --servidor-motor`
  con `large-v3-turbo` int8 (servicio-transcripcion-local 0.2.0, faster-whisper 1.2.1).
- Audio: `grabaciones/f11b_sonido.wav` (180 s). Commits: `6143542` y `979a83f`.
- La línea de base de Linux es el uso real del 2026-11-19: Ellos mediana 1,5 s, p90 2,4 s (125 frases).

## 1. Mismo audio, local contra remoto por localhost (`bench_vivo`)

`python -m bench.bench_vivo --sources ellos [--remote --host 127.0.0.1]`, alternadas entre
11:18 y 11:37. JSON: `2026-12-15_<hora>_vivo.json` y `2026-12-15_<hora>_vivo_remoto.json`;
log: `2026-12-15_vivo_remoto_localhost.log`.

| Corrida | Hora | Frases | Mediana (s) | p90 (s) | Máx (s) | VRAM pico total (MiB) |
|---|---|---|---|---|---|---|
| Local 1 | 11:18 | 19 | 1.445 | 2.083 | 2.095 | 1607 |
| Remoto 1 | 11:22 | 19 | 1.239 | 2.051 | 2.115 | 1572 |
| Local 2 | 11:25 | 19 | 1.514 | 2.288 | 2.309 | 2727 (*) |
| Remoto 2 | 11:28 | 19 | 1.453 | 2.073 | 2.089 | 1562 |
| Local 3 | 11:31 | 19 | 1.416 | 2.108 | 2.281 | 2837 (*) |
| Remoto 3 | 11:34 | 19 | 1.184 | 2.139 | 2.277 | 1882 |

(*) Con el servidor ya cargado en la misma GPU: dos modelos a la vez.
El protocolo TCP no agrega latencia medible (el remoto queda igual o mejor: su envío no
bloquea el bucle que alimenta el audio, que en local se atrasa hasta 2,4 s).

## 2. Desde la VM win11 (`bench_windows remote`)

`main.py --cli` en Windows con el motor remoto de Configuración (192.168.122.1:47615), el WAV
dos veces por el parlante (360 s), captura WASAPI. La VRAM, en el host con `bench_vram`.

| Corrida | Canales | Ellos: frases | Mediana (s) | p90 (s) | VRAM antes / pico (MiB) |
|---|---|---|---|---|---|
| 11:35 | Ellos y Tú (Tú: 36 frases, 2,8 s / 4,8 s) | 34 | 1.9 | 4.5 | 1460 / 2884 |
| 11:43 | Solo Ellos (Tú cerrado) | 34 | 1.3 | 2.1 | 1549 / 1832 |

Informes: `2026-12-15_w11_remoto_dos_canales.md`, `2026-12-15_w11_remoto_un_canal.md`;
VRAM: `2026-12-15_1135_vram_w11_remoto.json`, `2026-12-15_1143_vram_w11_remoto_un_canal.json`.

- Con dos canales, el micrófono de la VM recibe la misma grabación (el parlante del host que
  vuelve por SPICE): la GPU atiende dos voces continuas y Ellos sube, como ya se midió con dos canales (2,02 s
  contra 1,26 s). En uso real el micrófono habla mucho menos.
- La latencia es la del pie de la transcripción: del cierre de la frase (reloj del audio
  capturado) al texto final. El retardo de SPICE entre parlante y loopback no entra.

## Criterio de FC.8

- Captura de Windows y transcripción en la GPU del host: SI (`Motor remoto ... listo (cuda)`).
- Latencia de Ellos frente a Linux (1,5 s y 2,4 s): con un canal, 1,3 s y 2,1 s (34 frases).
- VRAM <= 5,5 GB: SI, pico total 2884 MiB (incluye el escritorio, ~300 MiB).
