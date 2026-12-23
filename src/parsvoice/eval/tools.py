"""Independent ASR and speaker-embedding loaders for evaluation (lazy, heavy imports).

Neither loader has been run against a real model by the author of this file. Licence status of
each tool is recorded in EVAL_TOOLS and docs/LICENSE_AUDIT.md; evaluation tools never ship.

ECAPA speaker similarity is DISABLED: ``ECAPA_REVIEW_COMPLETE`` must be changed in code (a reviewed,
committed change) after the VoxCeleb data-terms review. There is deliberately no environment
variable or CLI flag that can switch it on.
"""
from __future__ import annotations

import re
from typing import Sequence

import numpy as np

# Flip only after docs/LICENSE_AUDIT.md item 10 (ECAPA / VoxCeleb terms) is closed.
ECAPA_REVIEW_COMPLETE = False
ECAPA_SOURCE = "speechbrain/spkrec-ecapa-voxceleb"
_SHA40 = re.compile(r"[0-9a-f]{40}")

EVAL_TOOLS = {
    "whisper-large-v3-turbo": {"role": "ASR", "weights_license": "MIT (per third-party project README; "
        "verify on openai/whisper-large-v3-turbo card)", "training_data": "undisclosed (Whisper)", "status": "UNVERIFIED"},
    ECAPA_SOURCE: {"role": "speaker embedding", "weights_license": "Apache-2.0 (model card, verified)",
        "training_data": "VoxCeleb1+2 (terms not yet reviewed)", "status": "DISABLED until review"},
}


class EvalToolDisabledError(RuntimeError):
    """The requested evaluation tool is gated off pending its licence/data review."""


def require_full_sha(revision: str | None, what: str) -> str:
    if not revision or not _SHA40.fullmatch(revision):
        raise ValueError(f"{what}: revision must be a full 40-hex commit hash, got {revision!r} "
                         "(branch names such as 'main' are refused)")
    return revision


def _resample(audio: np.ndarray, sr: int, target: int = 16000) -> np.ndarray:
    if sr == target:
        return np.asarray(audio, np.float32)
    n = int(round(len(audio) * target / sr))
    return np.interp(np.linspace(0, len(audio) - 1, n), np.arange(len(audio)), audio).astype(np.float32)


def load_whisper_asr(revision: str, device: str = "cuda", language: str = "fa",
                     model_id: str = "openai/whisper-large-v3-turbo"):
    require_full_sha(revision, "whisper ASR")
    import torch  # noqa: PLC0415
    from transformers import pipeline  # noqa: PLC0415
    # transformers.pipeline applies `revision` to the config, model, tokenizer and feature extractor.
    # use_safetensors=True refuses pickle-based weight files.
    pipe = pipeline("automatic-speech-recognition", model=model_id, revision=revision, device=device,
                    torch_dtype=torch.float16 if device == "cuda" else torch.float32,
                    model_kwargs={"use_safetensors": True})

    def asr(audio: np.ndarray, sr: int) -> str:
        out = pipe({"raw": _resample(audio, sr), "sampling_rate": 16000}, chunk_length_s=30,
                   generate_kwargs={"language": language, "task": "transcribe"})
        return out["text"]
    return asr


def load_ecapa_embedder(revision: str | None = None, device: str = "cuda", local_files_only: bool = False):
    """Speaker-embedding loader. Disabled until the ECAPA/VoxCeleb review is complete.

    SpeechBrain 1.1.x takes the revision through ``fetch_config=FetchConfig(revision=...)``; a bare
    ``revision=`` keyword is NOT a fetch option there (it would be forwarded to the model
    constructor), which is why the previous version never pinned anything. The hparams file of this
    model is executable HyperPyYAML, so the revision must be pinned and reviewed.
    """
    if not ECAPA_REVIEW_COMPLETE:
        raise EvalToolDisabledError(
            "ECAPA speaker similarity is disabled: its VoxCeleb data/licence review "
            "(docs/LICENSE_AUDIT.md item 10) is not complete.")
    require_full_sha(revision, "ECAPA embedder")
    import torch  # noqa: PLC0415
    from speechbrain.inference.speaker import EncoderClassifier  # noqa: PLC0415
    from speechbrain.utils.fetching import FetchConfig  # noqa: PLC0415

    clf = EncoderClassifier.from_hparams(
        source=ECAPA_SOURCE, run_opts={"device": device},
        fetch_config=FetchConfig(revision=revision, allow_network=not local_files_only))

    def embed(audio: np.ndarray, sr: int) -> Sequence[float]:
        with torch.no_grad():
            e = clf.encode_batch(torch.tensor(_resample(audio, sr))[None].to(device))
        return e.squeeze().cpu().numpy().tolist()
    return embed
