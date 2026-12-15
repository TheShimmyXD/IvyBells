# Paquete servicio-transcripcion-local contra el motor de IvyBells (GPU y CPU)

Fecha: 2026-12-15, sobremesa recien reiniciada (GTX 1660 SUPER, driver 580.196.07).
Versiones iguales a la linea base de octubre: faster-whisper 1.2.1, ctranslate2 4.8.3,
cuBLAS 12.9.2.10, cuDNN 9.27.0.42. Paquete en el commit fd5c1fa.
Audio f11b (sonido y microfono, 180 s cada uno), large-v3-turbo int8, beam 5, vad_filter.

Ordenes (alternadas, tres veces cada una):

    PYTHONPATH=../servicio-transcripcion-local .venv/bin/python -m bench.bench_paquete --devices cuda
    .venv/bin/python -m bench.bench_motor --models large-v3-turbo --compute-types int8

## GPU

| Corrida | RTF sonido (seg.) | RTF micro (seg.) | VRAM pico MiB |
|---|---|---|---|
| motor 0900 | 0.0504 (16) | 0.0817 (46) | 1304 |
| motor 0902 | 0.0702 (18) | 0.0891 (35) | 1300 |
| motor 0903 | 0.0640 (20) | 0.0853 (39) | 1301 |
| **media motor** | **0.0615** | **0.0854** | **1302** |
| paquete 0858 | 0.0726 (19) | 0.0809 (36) | 1460 |
| paquete 0901 | 0.0634 (21) | 0.0851 (35) | 1334 |
| paquete 0902 | 0.0600 (22) | 0.0842 (60) | 1330 |
| **media paquete** | **0.0653 (+6 %)** | **0.0834 (-2 %)** | **1375 (+6 %)** |

Linea base de octubre (2026-10-17_1701.json, una sola corrida): sonido 0.0442, micro 0.0836, VRAM 1340.

## CPU

paquete 0858: sonido RTF 0.2659 (20 segmentos), carga 1.9 s; coincide con el humo de
las 08:15 (0.26).

## Lectura

- La llamada a transcribe, la lectura del WAV y la carga del modelo son las mismas en los
  dos; la dispersion entre corridas (sonido 0.050 a 0.073, segmentos 16 a 22) viene del
  reintento con temperatura de faster-whisper, que muestrea al azar.
- El 0.0442 de octubre no se repite hoy ni con el motor original (0.050 a 0.070): era una
  corrida suelta. Contra la media del mismo dia el paquete queda a +6 % (sonido), -2 %
  (micro) y +6 % (VRAM), dentro de +-10 %.
