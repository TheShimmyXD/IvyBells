"""Cuentas del banco de la ventana sobre muestras reales de Windows 11 (2026-12-14)."""

from pathlib import Path

from domain.bench.window_check import (
    Round,
    parse_listening_ports,
    parse_tasklist_pids,
    window_checks,
)

FIXTURES = Path(__file__).parent / "fixtures" / "windows"


def _read(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_tasklist_rows_give_their_pids():
    assert parse_tasklist_pids(_read("2026-12-14_tasklist.csv")) == {244}


def test_tasklist_notice_without_tasks_is_empty():
    assert parse_tasklist_pids(_read("2026-12-14_tasklist_empty.txt")) == set()


def test_netstat_listeners_are_filtered_by_host():
    text = _read("2026-12-14_netstat.txt")
    everywhere = parse_listening_ports(text, host="0.0.0.0")
    assert everywhere[4] == [80, 445]
    assert 135 in everywhere[556]
    assert all(port != 0 for ports in everywhere.values() for port in ports)
    local = parse_listening_ports(text)
    assert all(pid not in local for pid in (4, 556))


def _round(**changes) -> Round:
    base = {
        "mode": "close",
        "api_s": 1.2,
        "pythons_started": 2,
        "exe_gone_s": 0.3,
        "pythons_gone_s": 0.6,
        "pythons_left": 0,
        "graceful": True,
    }
    return Round(**(base | changes))


def test_checks_pass_only_when_every_round_is_clean():
    assert all(window_checks([_round(), _round(mode="kill")]).values())
    left = window_checks([_round(), _round(pythons_left=1)])
    assert not left["0 procesos de Python sueltos tras cerrar"]
    assert not window_checks([_round(api_s=None)])["la API anuncia su puerto en cada apertura"]
    assert not window_checks([_round(graceful=False)])[
        "la API apaga sola (sin el kill del sidecar)"
    ]
