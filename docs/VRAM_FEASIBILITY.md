# 8 GB VRAM feasibility (estimates, NOT measurements)

Hardware: RTX 5050 Laptop 8 GB, 16 GB RAM. Numbers below are arithmetic from published
parameter counts and were NOT measured; `run_benchmark.py` records the real `max_memory_allocated`.

| Model | Weights in bf16 | Expectation on 8 GB |
|---|---|---|
| Audio8-TTS-Persian (601M + codec) | ~1.2 GB | Should fit with large margin; the 0.6B family also documents an ONNX INT4 CPU path |
| Chatterbox Persian (~0.5B) | ~1 GB | Fits, but rejected on license |
| VibeVoice Persian | page lists 3B params stored as F32 (~12 GB on disk) -> ~6 GB bf16 | Tight with long-form KV cache and diffusion head; unresolved and license-blocked |

Other constraints
- RTX 50-series is Blackwell (compute capability 12.0). Verify the installed PyTorch
  build supports it: `python -c "import torch; print(torch.cuda.get_arch_list())"` should list `sm_120`.
  If not, install a CUDA 12.8+ build.
- Audio8 Persian pins `transformers>=4.57,<5`: keep it in an isolated venv.
- Run TTS and ASR sequentially (unload the TTS model before loading the ASR model) so they
  never share the 8 GB.
- Cloud GPU is not needed for benchmarking at these sizes. Any cloud job needs your approval first.

## Phase 2 notes
- Audio8-TTS 0.6B: 601,159,424 parameters excluding a separate ~337M-parameter codec (third-party model page) -> bf16
  weights ~1.2 GB + codec; KV cache for <=150-char chunks is small. Still an estimate until measured.
- Hardware gate: `scripts/check_hardware.py` (arch in torch arch list **and** a real bf16 matmul on the GPU).
- Not executed by the author of this repo: the preparing sandbox had no GPU, no torch and no access to huggingface.co.
