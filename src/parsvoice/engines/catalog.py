"""Candidate catalogue with verified license status (see docs/LICENSE_AUDIT.md).

Rejected / unresolved models are listed so that attempting to use them fails
loudly instead of silently shipping a non-commercial dependency.
"""
from __future__ import annotations

import time
from typing import Callable

from .audio8 import AUDIO8_LICENSE
from .base import (
    EngineLicense,
    EngineNotAvailableError,
    LicenseError,
    SynthesisRequest,
    SynthesisResult,
    TTSEngine,
)

_V = "2026-12-16"


class _Unimplemented(TTSEngine):
    def __init__(self, name: str, lic: EngineLicense, why: str) -> None:
        self.name, self.license, self._why = name, lic, why

    def load(self) -> None:
        raise EngineNotAvailableError(f"{self.name}: {self._why}")

    def synthesize(self, request: SynthesisRequest) -> SynthesisResult:
        raise EngineNotAvailableError(f"{self.name}: {self._why}")


class DummyEngine(TTSEngine):
    """Silent test double. Never produces benchmark-worthy output."""

    name = "dummy"
    is_test_double = True
    license = EngineLicense("n/a", "n/a", "n/a", True, _V, notes="test double")

    def load(self) -> None:
        return None

    def synthesize(self, request: SynthesisRequest) -> SynthesisResult:
        t0 = time.perf_counter()
        sr = 24000
        seconds = max(0.5, 0.35 * len(request.text.split()))
        return SynthesisResult([0.0] * int(sr * seconds), sr, time.perf_counter() - t0,
                               {"synthetic_test_engine": True})


CATALOG: dict[str, Callable[[], TTSEngine]] = {
    "dummy": DummyEngine,
    # EXPERIMENTAL: needs a configured backend; construct Audio8PersianEngine directly (see
    # scripts/run_benchmark.py). The catalogue entry exists so the license gate can be queried.
    "audio8-persian": lambda: _Unimplemented(
        "audio8-persian", AUDIO8_LICENSE,
        "experimental; construct parsvoice.engines.audio8.Audio8PersianEngine with a backend"),
    "chatterbox-persian-mit-claimed": lambda: _Unimplemented(
        "chatterbox-persian-mit-claimed",
        EngineLicense("MIT (amirzandi/Chatterbox-Persian-TTS card; unverified)", "Resemble Chatterbox MIT (card)",
                      "Thomcles/Persian-Farsi-Speech claimed Apache-2.0; provenance of the 417 h unverified, and the "
                      "Thomcles model trained on it is CC-BY-NC", None, _V,
                      ("https://huggingface.co/amirzandi/Chatterbox-Persian-TTS",),
                      "CANDIDATE, UNRESOLVED: data provenance/licence conflict."),
        "candidate not implemented"),
    "moss-nano-persian": lambda: _Unimplemented(
        "moss-nano-persian",
        EngineLicense("Apache-2.0 (nimaaaAI/MOSS-TTS-Nano-Persian card; unverified)",
                      "Apache-2.0 (OpenMOSS-Team/MOSS-TTS-Nano card)", "fine-tune data and base data not checked",
                      None, _V, ("https://huggingface.co/nimaaaAI/MOSS-TTS-Nano-Persian",),
                      "CANDIDATE, UNRESOLVED: training data not checked."),
        "candidate not implemented"),
    "chatterbox-persian": lambda: _Unimplemented(
        "chatterbox-persian",
        EngineLicense("CC-BY-NC-4.0 (Thomcles/Chatterbox-TTS-Persian-Farsi)", "see base repo",
                      "see model card", False, _V,
                      ("https://huggingface.co/Thomcles/Chatterbox-TTS-Persian-Farsi",),
                      "REJECTED: non-commercial weights."),
        "rejected: non-commercial license"),
    "vibevoice-persian": lambda: _Unimplemented(
        "vibevoice-persian",
        EngineLicense("metadata says apache-2.0; card says research-purpose use only",
                      "community fork (not audited)", "undisclosed 'custom dataset'", None, _V,
                      ("https://huggingface.co/C1Tech/VibeVoice_Persian_TTS",),
                      "UNRESOLVED: contradictory terms; treated as non-production."),
        "unresolved license: contradictory terms"),
}


def list_engines() -> list[str]:
    return sorted(CATALOG)


def get_engine(name: str) -> TTSEngine:
    try:
        return CATALOG[name]()
    except KeyError:
        raise KeyError(f"unknown engine {name!r}; available: {list_engines()}") from None


def require_commercial_ok(engine: TTSEngine) -> None:
    """Gate for production paths: only engines with verified permissive terms."""
    if engine.license.commercial_ok is not True:
        raise LicenseError(
            f"engine {engine.name!r} is not cleared for commercial use "
            f"(commercial_ok={engine.license.commercial_ok}). {engine.license.notes}"
        )
