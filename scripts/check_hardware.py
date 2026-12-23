"""Gate 5: does this PyTorch build actually support the GPU (sm_120 for RTX 50-series)?

Exit code 0 only if CUDA is available, the device architecture is in torch's arch list,
and a bf16 matmul + a small allocation really execute on the GPU.
    python scripts/check_hardware.py [--out benchmarks/results/hardware.json]
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from parsvoice.eval.environment import capture_environment  # noqa: E402


def check() -> dict:
    env = capture_environment()
    tc = env["torch_cuda"]
    result = {"environment": env, "checks": {}, "ok": False}
    c = result["checks"]
    c["torch_installed"] = tc.get("torch_installed", False)
    if not c["torch_installed"]:
        result["reason"] = "torch is not installed"
        return result
    c["cuda_available"] = tc["cuda_available"]
    if not tc["cuda_available"]:
        result["reason"] = "CUDA not available to torch (CPU-only build, or driver too old for this CUDA build)"
        return result
    c["arch"] = tc["arch"]
    c["arch_supported"] = tc["arch_supported"]
    c["is_sm_120"] = tc["arch"] == "sm_120"
    try:
        import torch
        a = torch.randn(512, 512, device="cuda", dtype=torch.bfloat16)
        (a @ a).sum().item()
        torch.cuda.synchronize()
        c["bf16_matmul_ran"] = True
    except Exception as e:  # noqa: BLE001
        c["bf16_matmul_ran"] = False
        result["reason"] = f"smoke matmul failed: {e}"
        return result
    result["ok"] = bool(c["arch_supported"] and c["bf16_matmul_ran"])
    if not result["ok"]:
        result["reason"] = "device architecture not in torch arch list; install a build with sm_120 (CUDA 12.8+)"
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    r = check()
    text = json.dumps(r, indent=2, ensure_ascii=False)
    print(text)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, "utf-8")
    sys.exit(0 if r["ok"] else 1)
