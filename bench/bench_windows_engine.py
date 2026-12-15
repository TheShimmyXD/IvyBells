"""
Banco del motor en Windows: DLL de cuBLAS y cuDNN, dispositivo elegido y una transcripción.

Uso (desde la raíz del repositorio, en Windows):
    .venv\\Scripts\\python -m bench.bench_windows engine [--model large-v3-turbo] [--live]

1. Prueba a cargar por nombre cada DLL de `nvidia/*/bin` tras `prepare_cuda_libraries`.
2. Sintetiza una voz con SAPI (System.Speech, WAV de 16 kHz) en una carpeta temporal.
3. Transcribe el WAV con el dispositivo que elija el motor (dos pasadas: la primera calienta).
4. Con `--live`, lanza `main.py --cli`, reproduce el WAV por el parlante y la detiene con
   CTRL_BREAK_EVENT, para que quede el pie con la latencia.

Deja la tabla en `bench/resultados/<fecha>_w11_motor.md`. Sale con 1 si no cumple el criterio.
"""

from __future__ import annotations

import argparse
import ctypes
import logging
import os
import platform
import signal
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from domain.transcription.live_state import CPU_NOTICE
from paths import BENCH_RESULTS_DIR, ROOT, TRANSCRIPTS_DIR

logger = logging.getLogger("bench_windows")

SPEECH_TEXT = (
    "Buenos días a todos. Hoy revisamos el avance del proyecto y los pendientes de la semana. "
    "El equipo de compras confirmó la entrega de los motores para el jueves. "
    "Falta cerrar la prueba de presión del tanque y enviar el informe al cliente. "
    "Si nadie tiene dudas, pasamos al siguiente punto de la agenda."
)
# Voz de SAPI a WAV PCM de 16 kHz, mono y 16 bits; el texto y la ruta llegan por entorno.
SAPI_SCRIPT = r"""
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$v = $s.GetInstalledVoices() | ForEach-Object { $_.VoiceInfo } |
    Where-Object { $_.Culture.Name -like 'es*' } | Select-Object -First 1
if ($v) { $s.SelectVoice($v.Name) }
$fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000,
    [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen,
    [System.Speech.AudioFormat.AudioChannel]::Mono)
$s.SetOutputToWaveFile($env:IVY_WAV, $fmt)
$s.Speak($env:IVY_TEXT)
Write-Output ("{0} ({1})" -f $s.Voice.Name, $s.Voice.Culture.Name)
$s.Dispose()
"""
READY_MARK = "Escuchando"
READY_TIMEOUT_S = 900
STOP_TIMEOUT_S = 120


def _package_version(name: str) -> str:
    try:
        return version(name)
    except PackageNotFoundError:
        return "no instalado"


def _versions() -> dict[str, str]:
    packages = (
        "servicio-transcripcion-local",
        "faster-whisper",
        "ctranslate2",
        "nvidia-cublas-cu12",
        "nvidia-cudnn-cu12",
    )
    return {
        "windows": platform.platform(),
        "python": platform.python_version(),
        "cpu": f"{platform.processor()} ({os.cpu_count()} hilos visibles)",
        **{name: _package_version(name) for name in packages},
    }


def probe_dlls() -> list[dict]:
    """Carga por nombre cada DLL de cuBLAS y cuDNN, como lo hará CTranslate2."""
    from services.service_whisper import cuda_library_dirs, prepare_cuda_libraries

    prepare_cuda_libraries("bench.bench_windows")
    rows: list[dict] = []
    for lib_dir in cuda_library_dirs():
        for dll in sorted(Path(lib_dir).glob("*.dll")):
            try:
                ctypes.WinDLL(dll.name)
                status = "carga"
            except OSError as exc:
                status = f"falla: {exc}"
            rows.append({"package": Path(lib_dir).parent.name, "dll": dll.name, "status": status})
    return rows


def ctranslate2_dlls() -> list[str]:
    """DLL que trae el propio paquete ctranslate2 (por si ya incluye algo de CUDA)."""
    import ctranslate2

    return sorted(p.name for p in Path(ctranslate2.__file__).parent.glob("*.dll"))


def synthesize_speech(wav: Path) -> str:
    """Escribe `SPEECH_TEXT` hablado en `wav`; devuelve la voz usada."""
    env = {**os.environ, "IVY_WAV": str(wav), "IVY_TEXT": SPEECH_TEXT}
    result = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", SAPI_SCRIPT],
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
        check=True,
    )
    return result.stdout.strip().splitlines()[-1]


def transcribe_file(wav: Path, model_name: str, compute_type: str) -> dict:
    """Carga el modelo en el dispositivo elegido y transcribe el WAV dos veces."""
    from services.service_whisper import load_audio, load_engine

    audio = load_audio(wav)
    duration_s = len(audio) / 16000
    engine = load_engine(model_name, compute_type)
    passes: list[float] = []
    text = ""
    for _ in range(2):
        started = time.perf_counter()
        segments = engine.transcribe(audio, language="es", beam_size=5)
        passes.append(time.perf_counter() - started)
        text = " ".join(segment.text for segment in segments)
    return {
        "device": engine.device,
        "duration_s": duration_s,
        "load_s": engine.load_seconds,
        "passes_s": passes,
        "rtf": passes[-1] / duration_s,
        "text": text,
    }


def _play(wav: Path) -> None:
    from services.service_soundcard import load_soundcard
    from services.service_whisper import load_audio

    load_soundcard().default_speaker().play(load_audio(wav), samplerate=16000)


def run_live(wav: Path, model_name: str, tail_s: float, log_path: Path, repeat: int = 1) -> dict:
    """`main.py --cli` con el WAV sonando `repeat` veces por el parlante; devuelve lo que dejó."""
    before = set(TRANSCRIPTS_DIR.glob("*.md")) if TRANSCRIPTS_DIR.is_dir() else set()
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    with log_path.open("w", encoding="utf-8") as log:
        proc = subprocess.Popen(
            [sys.executable, "main.py", "--cli", "--model", model_name],
            cwd=ROOT,
            stdout=log,
            stderr=subprocess.STDOUT,
            env=env,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
        )
        started = time.monotonic()
        while READY_MARK not in log_path.read_text(encoding="utf-8", errors="replace"):
            if proc.poll() is not None or time.monotonic() - started > READY_TIMEOUT_S:
                proc.kill()
                return {"ready_s": None, "log": log_path.read_text(encoding="utf-8")}
            time.sleep(1.0)
        ready_s = time.monotonic() - started
        for _ in range(repeat):
            _play(wav)
        time.sleep(tail_s)
        proc.send_signal(signal.CTRL_BREAK_EVENT)
        try:
            code = proc.wait(timeout=STOP_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            proc.kill()
            code = None
    new = sorted(set(TRANSCRIPTS_DIR.glob("*.md")) - before)
    return {
        "ready_s": ready_s,
        "exit_code": code,
        "transcript": new[-1] if new else None,
        "log": log_path.read_text(encoding="utf-8", errors="replace"),
    }


def run_engine(args: argparse.Namespace) -> int:
    dlls = probe_dlls()
    bundled = ctranslate2_dlls()
    import ctranslate2

    cuda_count = ctranslate2.get_cuda_device_count()
    cpu_types = sorted(ctranslate2.get_supported_compute_types("cpu"))
    with tempfile.TemporaryDirectory(prefix="ivybells_") as tmp:
        wav = Path(tmp) / "voz.wav"
        voice = synthesize_speech(wav)
        logger.info("Voz %s; transcribiendo en el dispositivo que elija el motor", voice)
        result = transcribe_file(wav, args.model, args.compute_type)
        logger.info("%s: RTF %.2f, carga %.1f s", result["device"], result["rtf"], result["load_s"])
        live = None
        if args.live:
            log_path = BENCH_RESULTS_DIR / f"{_result_stem(result)}_cli.log"
            live = run_live(wav, args.model, args.tail, log_path)
    on_cpu = result["device"] == "cpu"
    checks = {
        "el motor elige cuda con GPU y cpu sin ella": on_cpu == (cuda_count == 0),
        "el WAV da texto": bool(result["text"].strip()),
    }
    if live is not None:
        lines = _transcript_lines(live.get("transcript"))
        notice = "la consola avisa que corre en CPU" if on_cpu else "la consola no avisa CPU"
        checks[notice] = (CPU_NOTICE in live["log"]) == on_cpu
        # La voz suena por el parlante: su frase es de Ellos. Las de Tú pueden ser del cuarto.
        checks["main.py --cli deja al menos una frase de Ellos"] = any(
            line.startswith("- **") and "Ellos:**" in line for line in lines
        )
    out = BENCH_RESULTS_DIR / f"{_result_stem(result)}.md"
    report = _report(args, voice, dlls, bundled, cuda_count, cpu_types, result, live, checks)
    out.write_text(report, encoding="utf-8")
    logger.info("Resultado en %s", out.relative_to(ROOT))
    for label, ok in checks.items():
        logger.info("%s: %s", label, "SI" if ok else "NO")
    return 0 if all(checks.values()) else 1


def _result_stem(result: dict) -> str:
    """Nombre del resultado: el de la VM (en CPU) o, con GPU, uno propio que no lo pisa."""
    suffix = "" if result["device"] == "cpu" else "_gpu"
    return f"{datetime.now():%Y-%m-%d}_w11_motor{suffix}"


def _transcript_lines(path: Path | None) -> list[str]:
    if path is None:
        return []
    return path.read_text(encoding="utf-8").splitlines()


def _report(args, voice, dlls, bundled, cuda_count, cpu_types, result, live, checks) -> str:
    loaded = sum(1 for row in dlls if row["status"] == "carga")
    on_gpu = result["device"] != "cpu"
    where = "en la GPU" if on_gpu else "en la VM (CPU)"
    lines = [
        f"# Motor en Windows 11, {where} ({datetime.now():%Y-%m-%d %H:%M})",
        "",
        f"Orden: `python -m bench.bench_windows engine --model {args.model} "
        f"--compute-type {args.compute_type}{' --live' if args.live else ''}` "
        "(`bench/bench_windows_engine.py`).",
        "",
        *[f"- {key}: {value}" for key, value in _versions().items()],
        f"- GPU CUDA vistas por CTranslate2: {cuda_count}. Tipos en CPU: {', '.join(cpu_types)}.",
        f"- DLL dentro de ctranslate2: {', '.join(bundled) or 'ninguna'}.",
        "",
        f"## DLL de cuBLAS y cuDNN ({loaded} de {len(dlls)} cargan por nombre)",
        "",
        "| Paquete | DLL | Resultado |",
        "|---|---|---|",
        *[f"| {row['package']} | {row['dll']} | {row['status']} |" for row in dlls],
        "",
        "## Transcripción de un WAV sintético",
        "",
        f"- Voz SAPI: {voice}; {result['duration_s']:.1f} s de audio.",
        f"- Dispositivo elegido: **{result['device']}**; carga {result['load_s']:.1f} s.",
        f"- Pasadas: {', '.join(f'{s:.1f} s' for s in result['passes_s'])}; "
        f"**RTF {result['rtf']:.2f}** (la segunda pasada).",
        "",
        f"> Leído: {SPEECH_TEXT}",
        ">",
        f"> Transcrito: {result['text'].strip()}",
        "",
    ]
    if live is not None:
        lines += _live_section(live, args.tail)
    lines += [
        "## Criterio (FC.5)",
        "",
        *[f"- {label}: {'SI' if ok else 'NO'}" for label, ok in checks.items()],
        "",
        "La latencia en vivo es la del pie de la transcripción."
        if on_gpu
        else "El retardo de la VM y SPICE no es una cifra de latencia; las cifras de GPU son de FC.8.",
        "",
    ]
    return "\n".join(lines)


def _live_section(live: dict, tail_s: float) -> list[str]:
    if live["ready_s"] is None:
        tail = live["log"].strip().splitlines()[-5:]
        return ["## main.py --cli", "", "No llegó a escuchar. Final del log:", "", *tail, ""]
    path = live.get("transcript")
    lines = _transcript_lines(path)
    phrases = [line for line in lines if line.startswith("- **")]
    # Solo se copian las de Ellos (la voz sintética); las de Tú son lo que oye el micrófono
    # en la sala y no van a un archivo versionado.
    voice = [line for line in phrases if "Ellos:**" in line]
    footer = [line.strip().removeprefix("- ") for line in lines if "mediana" in line]
    status = [line for line in live["log"].splitlines() if CPU_NOTICE in line][:1]
    gaps = live["log"].count('data discontinuity in recording"')
    return [
        "## main.py --cli con el WAV por el parlante",
        "",
        f"- Listo para escuchar a los {live['ready_s']:.1f} s; cola {tail_s:g} s; "
        f"salida {live['exit_code']}.",
        f"- Aviso en la consola: {status[0].strip() if status else 'ninguno'}",
        f"- Avisos de discontinuidad de soundcard: {gaps}.",
        f"- Transcripción: `{path.relative_to(ROOT).as_posix() if path else 'ninguna'}`, "
        f"{len(phrases)} frases: {len(voice)} de Ellos y {len(phrases) - len(voice)} de Tú "
        "(el micrófono; su texto no se copia).",
        *[f"  {line}" for line in voice[:8]],
        *[f"- {line}" for line in footer[:2]],
        "",
    ]


def add_engine_parser(commands) -> None:
    engine = commands.add_parser("engine", help="DLL de CUDA, dispositivo y una transcripción")
    engine.add_argument("--model", default="large-v3-turbo")
    engine.add_argument("--compute-type", default="int8")
    engine.add_argument("--live", action="store_true", help="también main.py --cli")
    engine.add_argument("--tail", type=float, default=60.0, help="espera tras el audio (s)")
