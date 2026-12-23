"""Capture the facts needed to reproduce a run (all optional, never invented)."""
from __future__ import annotations

import importlib.metadata as md
import json
import platform
import shutil
import subprocess
import sys

_PKGS = ("torch", "torchaudio", "transformers", "huggingface_hub", "tokenizers",
         "safetensors", "accelerate", "numpy", "soundfile", "parsvoice")


def _version(pkg: str) -> str | None:
    try:
        return md.version(pkg)
    except md.PackageNotFoundError:
        return None


def _nvidia_smi() -> dict | None:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return None
    try:
        out = subprocess.run(
            [exe, "--query-gpu=name,driver_version,memory.total", "--format=csv,noheader"],
            capture_output=True, text=True, timeout=10, check=True).stdout.strip()
        name, driver, mem = [p.strip() for p in out.splitlines()[0].split(",")]
        return {"name": name, "driver": driver, "memory_total": mem}
    except Exception:  # noqa: BLE001 - diagnostics must not crash a run
        return None


def torch_cuda_info() -> dict:
    info: dict = {"torch_installed": False}
    try:
        import torch  # noqa: PLC0415
    except ImportError:
        return info
    info.update(torch_installed=True, torch_version=torch.__version__,
                torch_cuda_build=getattr(torch.version, "cuda", None),
                cuda_available=bool(torch.cuda.is_available()))
    if info["cuda_available"]:
        cap = torch.cuda.get_device_capability(0)
        arch = f"sm_{cap[0]}{cap[1]}"
        archs = list(torch.cuda.get_arch_list())
        info.update(device_name=torch.cuda.get_device_name(0), capability=list(cap),
                    arch=arch, arch_list=archs, arch_supported=arch in archs,
                    total_vram_mb=round(torch.cuda.get_device_properties(0).total_memory / 2**20))
    return info


def capture_environment() -> dict:
    return {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "packages": {p: _version(p) for p in _PKGS},
        "nvidia_smi": _nvidia_smi(),
        "torch_cuda": torch_cuda_info(),
    }


if __name__ == "__main__":
    print(json.dumps(capture_environment(), indent=2))
