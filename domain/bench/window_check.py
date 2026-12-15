"""
Cuentas puras del banco de la ventana en Windows: procesos de `tasklist` y puertos que
escuchan en `netstat`, para ver que la API arranca y que al cerrar no queda ningun Python.

Formatos tomados de Windows 11 en español (`tests/fixtures/windows/`): `tasklist /NH /FO CSV`
da una fila entre comillas por proceso o un aviso sin comillas si no hay ninguno, y
`netstat -ano -p TCP` deja el estado `LISTENING` sin traducir.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass

LISTENING = "LISTENING"


def parse_tasklist_pids(text: str) -> set[int]:
    """PID de cada fila de `tasklist /NH /FO CSV`; el aviso de "no hay tareas" no cuenta."""
    pids: set[int] = set()
    for row in csv.reader(line for line in text.splitlines() if line.startswith('"')):
        if len(row) >= 2 and row[1].isdigit():
            pids.add(int(row[1]))
    return pids


def parse_listening_ports(text: str, host: str = "127.0.0.1") -> dict[int, list[int]]:
    """PID -> puertos TCP en `LISTENING` sobre `host`, de `netstat -ano -p TCP`."""
    ports: dict[int, list[int]] = {}
    for line in text.splitlines():
        fields = line.split()
        if len(fields) != 5 or fields[0] != "TCP" or fields[3] != LISTENING:
            continue
        address, _, port = fields[1].rpartition(":")
        if address == host and port.isdigit() and fields[4].isdigit():
            ports.setdefault(int(fields[4]), []).append(int(port))
    return ports


@dataclass(frozen=True, slots=True)
class Round:
    """Una apertura y un cierre de la ventana."""

    mode: str
    api_s: float | None
    pythons_started: int
    exe_gone_s: float | None
    pythons_gone_s: float | None
    pythons_left: int
    graceful: bool


def window_checks(rounds: list[Round]) -> dict[str, bool]:
    """El *Terminado* de la ventana: la API arranca y no queda ningun Python suelto."""
    return {
        "la API anuncia su puerto en cada apertura": all(r.api_s is not None for r in rounds),
        "la ventana se cierra en cada vuelta": all(r.exe_gone_s is not None for r in rounds),
        "0 procesos de Python sueltos tras cerrar": all(r.pythons_left == 0 for r in rounds),
        "la API apaga sola (sin el kill del sidecar)": all(r.graceful for r in rounds),
    }
