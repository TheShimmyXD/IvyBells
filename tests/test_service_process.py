from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from fake_cli import write_fake_cli

from paths import user_data_dir
from services.service_process import group_kwargs, resolve_executable, terminate_tree


def test_group_kwargs_per_platform():
    assert group_kwargs("linux") == {"start_new_session": True}
    flags = group_kwargs("win32")["creationflags"]
    # CREATE_NEW_PROCESS_GROUP y CREATE_NO_WINDOW.
    assert flags & 0x200 and flags & 0x8000000


def test_resolve_executable_uses_the_path(tmp_path, monkeypatch):
    # En Windows la CLI falsa es fake_tool.cmd: se encuentra por el nombre sin extensión.
    expected = write_fake_cli(tmp_path / "fake_tool", "pass")
    monkeypatch.setenv("PATH", str(tmp_path))
    assert Path(resolve_executable("fake_tool")) == Path(expected)
    assert resolve_executable("no_existe_ivybells") == "no_existe_ivybells"


def test_terminate_tree_ends_a_running_process():
    process = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(30)"], **group_kwargs()
    )
    terminate_tree(process, grace_s=2.0)
    assert process.poll() is not None


def test_terminate_tree_on_a_finished_process_is_harmless():
    process = subprocess.Popen([sys.executable, "-c", "pass"], **group_kwargs())
    process.wait()
    terminate_tree(process, grace_s=0.5)


def test_user_data_dir_per_platform(monkeypatch, tmp_path):
    assert user_data_dir("linux") == Path.home() / ".local" / "share" / "ivybells"
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert user_data_dir("win32") == tmp_path / "ivybells"
    monkeypatch.delenv("LOCALAPPDATA")
    assert user_data_dir("win32") == Path.home() / "AppData" / "Local" / "ivybells"
