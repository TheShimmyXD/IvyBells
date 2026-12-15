# Latencia en vivo de Ellos: paquete común contra el motor propio (2026-12-15)

- Sobremesa, GTX 1660 Super, driver 580; `large-v3-turbo` int8, beam 5, bloques de 0,1 s,
  provisional cada 1,0 s. Mismo `.venv` (faster-whisper 1.2.1) para los dos lados.
- Audio: `grabaciones/f11b_sonido.wav` (180 s), solo la fuente Ellos, a ritmo real.
- Base: código de `405cd7c` (motor y CUDA propios), extraído con `git archive`. Paquete:
  `d73cc19` (servicio-transcripcion-local 0.1.0).
- 3+3 corridas alternadas (base, paquete, base...) entre 09:52 y 10:11:
  `python -m bench.bench_vivo --sources ellos` en cada carpeta. JSON: `2026-12-15_<hora>_vivo.json`
  (paquete) y `2026-12-15_<hora>_vivo_base405cd7c.json` (base).

| Corrida | Hora | Frases | Mediana (s) | p90 (s) | Máx (s) | 1er provisional (s) |
|---|---|---|---|---|---|---|
| Base 1 | 09:55 | 19 | 1.334 | 2.102 | 2.140 | 3.166 |
| Paquete 1 | 09:58 | 19 | 1.198 | 2.158 | 2.245 | 3.201 |
| Base 2 | 10:01 | 19 | 1.441 | 2.137 | 2.171 | 3.128 |
| Paquete 2 | 10:04 | 19 | 1.190 | 2.089 | 2.230 | 3.202 |
| Base 3 | 10:07 | 19 | 1.247 | 2.128 | 2.194 | 3.201 |
| Paquete 3 | 10:10 | 19 | 1.513 | 1.990 | 2.127 | 3.030 |

## Con las 57 frases de cada lado

| Lado | Frases | Mediana (s) | p90 (s) | Máx (s) |
|---|---|---|---|---|
| Base (405cd7c) | 57 | 1.331 | 2.122 | 2.194 |
| Paquete (d73cc19) | 57 | 1.213 | 2.089 | 2.245 |

## Criterio (FT.2)

- Latencia de Ellos no peor que 1,5 s (mediana) y 2,4 s (p90): SI, 1,21 s y 2,09 s con 57 frases.
- Una corrida suelta del paquete dio 1,513 s de mediana con 19 frases; la base va de 1,25 a
  1,44 s en las suyas: es la dispersión entre corridas, no una diferencia del paquete.
