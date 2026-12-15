"""Relanzamiento con CUDA en Linux: lleva la raíz del proyecto y no pierde lo previo."""

from __future__ import annotations

import os
import sys

import pytest
from transcripcion_local import cuda

from paths import ROOT
from services import service_whisper


@pytest.fixture
def execve_calls(monkeypatch):
    calls: list[tuple[str, list[str], dict[str, str]]] = []
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(cuda, "cuda_library_dirs", lambda: ["/cublas", "/cudnn"])
    monkeypatch.setattr(os, "execve", lambda exe, argv, env: calls.append((exe, argv, env)))
    return calls


def test_reexec_adds_libraries_and_project_root(monkeypatch, execve_calls):
    monkeypatch.setenv("LD_LIBRARY_PATH", "/previa")
    monkeypatch.setenv("PYTHONPATH", "/otra")

    service_whisper.prepare_cuda_libraries("main")

    ((_exe, argv, env),) = execve_calls
    assert argv[1:3] == ["-m", "main"]
    assert env["LD_LIBRARY_PATH"].split(os.pathsep) == ["/cublas", "/cudnn", "/previa"]
    assert env["PYTHONPATH"].split(os.pathsep) == [str(ROOT), "/otra"]


def test_no_reexec_when_libraries_already_set(monkeypatch, execve_calls):
    monkeypatch.setenv("LD_LIBRARY_PATH", os.pathsep.join(["/cublas", "/cudnn"]))

    service_whisper.prepare_cuda_libraries("main")

    assert execve_calls == []
