"""Carga de cuBLAS y cuDNN, elección del dispositivo y nvidia-smi opcional (sin GPU)."""

from __future__ import annotations

import os
import sys
import types

import pytest

from services import service_gpu, service_whisper


def test_windows_dll_directories_added_once(monkeypatch):
    added: list[str] = []
    monkeypatch.setattr(os, "add_dll_directory", added.append, raising=False)
    monkeypatch.setattr(service_whisper, "_dll_directories", [])
    monkeypatch.setenv("PATH", "windows")

    service_whisper.add_windows_dll_directories(["cublas_bin", "cudnn_bin"])
    service_whisper.add_windows_dll_directories(["cublas_bin"])

    assert added == ["cublas_bin", "cudnn_bin"]
    assert os.environ["PATH"].split(os.pathsep)[:2] == ["cudnn_bin", "cublas_bin"]


def test_prepare_on_windows_does_not_reexec(monkeypatch):
    calls: list[list[str]] = []
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(service_whisper, "cuda_library_dirs", lambda: ["C:\\cublas\\bin"])
    monkeypatch.setattr(service_whisper, "add_windows_dll_directories", calls.append)
    monkeypatch.setattr(
        service_whisper, "reexec_with_cuda_libraries", lambda _m: pytest.fail("relanzó")
    )

    service_whisper.prepare_cuda_libraries("main")

    assert calls == [["C:\\cublas\\bin"]]


@pytest.mark.parametrize(("count", "device"), [(1, "cuda"), (0, "cpu")])
def test_pick_device_follows_ctranslate2(monkeypatch, count, device):
    fake = types.SimpleNamespace(get_cuda_device_count=lambda: count)
    monkeypatch.setitem(sys.modules, "ctranslate2", fake)
    assert service_whisper.pick_device() == device


def test_pick_device_falls_back_when_cuda_query_fails(monkeypatch):
    def broken() -> int:
        raise RuntimeError("cudaGetDeviceCount failed")

    monkeypatch.setitem(
        sys.modules, "ctranslate2", types.SimpleNamespace(get_cuda_device_count=broken)
    )
    assert service_whisper.pick_device() == "cpu"


@pytest.mark.parametrize(
    ("device", "asked", "used"),
    [
        ("cpu", "int8_float16", "int8"),
        ("cpu", "float16", "int8"),
        ("cpu", "int8", "int8"),
        ("cuda", "int8_float16", "int8_float16"),
    ],
)
def test_compute_type_for_device(device, asked, used):
    assert service_whisper.compute_type_for(device, asked) == used


def test_without_nvidia_smi_no_queries(monkeypatch):
    monkeypatch.setattr(service_gpu.shutil, "which", lambda _name: None)
    monkeypatch.setattr(service_gpu, "_query_gpu", lambda _f: pytest.fail("llamó a nvidia-smi"))

    assert service_gpu.gpu_identity()["gpu"] == "sin nvidia-smi"
    with service_gpu.VramSampler() as sampler:
        pass
    assert sampler.samples_mib == []
