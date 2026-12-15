"""
Consultas a la GPU NVIDIA (nvidia-smi) para fechar y medir las corridas del banco.

Vienen del paquete común `transcripcion_local`; este módulo las expone para que fuera de
`services/` nadie lo importe. Sin nvidia-smi (Windows sin GPU, driver recién actualizado
sin reiniciar) no consultan nada y la VRAM no se mide.
"""

from __future__ import annotations

from transcripcion_local import VramSampler, gpu_identity, has_nvidia_smi, memory_used_mib

__all__ = ["VramSampler", "gpu_identity", "has_nvidia_smi", "memory_used_mib"]
