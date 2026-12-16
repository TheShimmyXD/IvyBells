# Changelog

Todos los cambios relevantes de IvyBells se registran aquí.
Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y versiones
[SemVer](https://semver.org/lang/es/): MAYOR.MENOR.PARCHE.

## [Sin publicar]

## [0.4.0] - 2026-12-15

### Añadido
- Motor remoto: `main.py --servidor-motor` sirve el modelo por TCP con token, y la app o
  `main.py --cli` lo usan desde otra máquina (Configuración > Motor, con «Probar conexión»).
  Desde la VM de Windows, Ellos con mediana 1,3 s y p90 2,1 s (34 frases) y VRAM pico
  2884 MiB (`bench/resultados/2026-12-15_fc8_motor_remoto.md`).
- La consola usa el motor y los canales cerrados de Configuración, como la ventana.

### Cambiado
- El motor viene del paquete común `servicio-transcripcion-local` v0.2.1. Ellos en vivo,
  57 frases: 1,21 s / 2,09 s, frente a 1,33 s / 2,12 s del motor propio
  (`bench/resultados/2026-12-15_vivo_paquete_vs_motor.md`).

### Corregido
- La ventana compilada (Linux y Windows) no mostraba los íconos: la fuente se incrustaba en
  el CSS y la política de seguridad de la ventana la bloqueaba.
- En Windows de 64 bits, `soundcard` 0.4.6 reservaba 16 bytes para un PROPVARIANT que mide
  24. Al leer los canales de un dispositivo se corrompía el heap y el proceso caía al azar
  (`main.py --fuentes` salía sin mensaje). `services/service_soundcard.py` reserva el tamaño
  real y en cero; en un portátil con Realtek, 5 de 5 corridas sin caída (antes, 4 de 5 caían).
- Si el motor fallaba en vivo (por ejemplo, cuBLAS que no carga), el error no llegaba al log:
  el cierre volvía a llamar al motor y se quedaba colgado. `LiveSession` lo anota antes de
  cerrar.
- La consola lanzada desde otro proceso que ya había preparado CUDA (el banco del motor) no
  cargaba cuBLAS. Arreglado en servicio-transcripcion-local v0.2.1, que ahora se instala.
- El servidor del motor remoto rechazaba al segundo cliente con un RST en Windows y el cliente
  podía no leer el «ocupado» (WinError 10053). Ahora manda el error y cierra en orden.

## [0.3.1] - 2026-12-15

### Corregido
- La API no arrancaba en Windows con Python 3.12: `os.fchmod` solo existe ahí desde 3.13.
  Medido en la VM con 3.12.10: instalación limpia en 158 s y la API abre en 3,1 s
  (`bench/resultados/2026-12-15_w11_instalador.md`).

## [0.3.0] - 2026-12-14

Windows 11: la misma app, instalada sin administrador. Medido en una VM sin GPU
(`bench/resultados/2026-12-14_w11_*.md`).

### Agregado
- Instalador `install.ps1`: entorno virtual, dependencias, la ventana (`IvyBells.exe`)
  bajada del release con su SHA-256 y un acceso en el menú Inicio.
- Captura en Windows con WASAPI: loopback del parlante («Ellos») y micrófono («Tú»).
- Motor en Windows: cuBLAS y cuDNN cargados en el proceso; sin GPU NVIDIA corre en CPU y
  la ventana lo avisa.
- Ventana de Windows: el CI compila `IvyBells.exe` y, al publicar un release, lo sube con
  su SHA-256.
- CI: pytest también en Windows y con Python 3.12 y 3.13.

### Cambiado
- Python 3.12 o superior (antes 3.13).
- La CLI de Claude se lanza y se cierra con todo su árbol de procesos también en Windows.
- Rutas y saltos de línea del contexto del Agente iguales en Windows y Linux.

### Corregido
- Dos módulos de la web cuyos nombres solo diferían en mayúsculas (rompían en Windows).

## [0.2.1] - 2026-11-20

Limpieza y repositorio listo para otra máquina: copia de `jacck_common` en `vendor/`,
instalación más liviana, CI en cada push y la ventana con letras e iconos de 61 KB.

### Agregado
- Captura de la ventana en el README (demo de la interfaz, tema claro y oscuro).
- CI en GitHub Actions: ruff, pytest y Vitest en cada push, sin GPU ni audio.
- Prueba de versión única: falla si `pyproject.toml`, `web/package.json` y su lock,
  `tauri.conf.json`, `Cargo.toml` o `Cargo.lock` no coinciden.

### Cambiado
- La API local y el crate de Tauri de `jacck_common` van copiados en `vendor/jacck_common/`,
  con `vendor/sync_jacck_common.py` y una prueba que falla si la copia se aparta: IvyBells se
  instala en otra máquina sin `../jacck_common`. `.cargo/config.toml` pasa a ser local.
- Instalación más liviana: `install.sh` deja la ventana (12 MB) en `desktop/bin/` y borra
  `desktop/src-tauri/target/` y `web/node_modules/`; un clon limpio pasa de ~4,1 GB a 2,7 GB.
- Vitest sin aislar cada archivo: de 3,3 s a 1,6 s.
- Limpieza: sin `noqa` que no silencian nada (`RUF100`), sin ajustes locales ni perfil viejo
  sin uso, ayudantes de hilos en `app/background.py`, modelo y precisión por defecto en
  `domain/transcription/engine.py`, sin copias en `web/src` y `settings_router` partido en
  Claude y cuenta, perfiles y contextos.
- La demo de la interfaz muestra en el pie la latencia medida en uso real.
- Letras e iconos más livianos: IBM Plex recortado a latín en WOFF2 (como «IvyBells Sans» y
  «IvyBells Mono», por el nombre reservado de la OFL) y Phosphor con solo sus 39 iconos, con
  `resources/build_web_fonts.py` para regenerarlos. Las fuentes de `web/dist` pasan de 723 KB a
  61 KB y `web/dist` de 1,22 MB a 0,55 MB.

### Corregido
- `web/` declara `@types/node`: en un `npm ci` limpio `tsc` no encontraba `node:url`.
- La prueba de provisionales del streaming usa un reloj falso: ya no falla con la máquina
  cargada.

## [0.2.0] - 2026-11-20

La ventana pasa a ser web (Tauri, React y TypeScript) sobre el mismo Python, y la de Qt se
retira. Medido en uso real (125 frases de «Ellos»): latencia mediana 1,5 s, p90 2,4 s.

### Agregado
- Ventana de Tauri con tres módulos (En vivo, con el Agente dentro, y Configuración), temas
  claro y oscuro, y la barra lateral que se pliega al salir el ratón.
- API local (`main.py --api`) con canales SSE para la escucha, el Agente y el chat; la abre y
  la cierra la ventana.
- En vivo: burbujas por hablante, selector de equipo de «Ellos» y «Tú» en la cabecera de cada
  canal, menú del modelo de transcripción, «Seguir en vivo» flotante, marca «Reanudada HH:MM»
  y Guardar `.md` con el diálogo nativo.
- Agente: marcar con clic izquierdo y derecho, Esc y Cancelar, interruptor Anticipado, barra
  de contexto con su desglose y pestaña Chat con respuestas en Markdown.
- Configuración: pestañas Claude (cuenta, modelo, esfuerzo, respaldo y tiempo), Perfil del
  agente (editor con guardado automático) y Contexto (peso por archivo, abrir la carpeta).
- `main.py --install-launcher` deja IvyBells en el menú de aplicaciones con su logo;
  `install.sh` instala `jacck_common` y compila la ventana si encuentra npm y cargo.
- Al detener la escucha, el `.md` termina con la latencia de cada canal (mediana, p90 y
  cuántas frases se midieron), y la misma línea queda en el log.
- Logo de IvyBells (campana dentro del sello ocre de vid2aud y Molink) en el README, en
  versión clara y oscura.

### Cambiado
- `main.py` y el acceso del menú abren la ventana de Tauri (binario de release, sin Vite).
- El código se ordena por conceptos (`domain/`, `services/`, `app/`, `entrypoints/`): la
  escucha, el Agente, el chat, los perfiles y la configuración ya no dependen de Qt.
- Los colores de la interfaz se editan en `web/src/shared/theme/tokens.css`.

### Quitado
- La ventana de Qt (PySide6), `main.py --qt`, `captura_ui.py` y sus pruebas. El entorno pesa
  unos 670 MB menos.

### Corregido
- Un solo `.md` por apertura de la app, y Guardar funciona con la escucha corriendo.
- La app no arrancaba fuera de su carpeta (`python /ruta/main.py`): el relanzamiento con
  cuBLAS y cuDNN no encontraba `main`.
- Una respuesta larga del chat ya no estira el panel del Agente fuera de la ventana.

## [0.1.0] - 2026-11-06

Primera versión en GitHub.

### Agregado
- Transcripción en vivo y local en la GPU con faster-whisper (`large-v3-turbo` int8 por
  defecto): lo que suena por los parlantes («Ellos», la fuente `.monitor` de PipeWire) y el
  micrófono («Tú»), con VAD, frases provisionales y confirmación por acuerdo.
- Fuentes leídas con `pactl` según la salida y la entrada predeterminadas, sin cambiarlas;
  aviso único cuando una fuente se sustituye.
- Ventana PySide6 con tres módulos (Transcripción, Agente y Configuración), temas claro y
  oscuro, y modelo, fuentes y módulo recordados entre sesiones.
- Módulo Agente: respuestas de Claude Code (`claude -p` aislado) según un perfil y el
  contexto de la empresa (PDF, Word y Markdown), con modo Anticipado, selección por mensaje
  completo, contextos con nombre y barra de contexto por partes.
- Chat propio en la columna del Agente, con modelo y esfuerzo independientes.
- Modo consola (`main.py --cli`) con la transcripción en `.md`, y `main.py --fuentes`.
- Bancos del motor, en vivo y de Claude, con sus corridas en `bench/resultados/`.
- `install.sh`: entorno virtual, dependencias y acceso en el menú de aplicaciones.
