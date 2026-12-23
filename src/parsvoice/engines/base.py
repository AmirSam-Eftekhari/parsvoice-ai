"""Model-agnostic engine interface. The application and evaluation code only
ever talk to :class:`TTSEngine`, so the underlying model is replaceable."""
from __future__ import annotations

import abc
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence


class EngineNotAvailableError(RuntimeError):
    """Engine is declared but not implemented / its dependencies are missing."""


class LicenseError(RuntimeError):
    """Engine is not cleared for commercial use."""


@dataclass(frozen=True)
class EngineLicense:
    """License facts, tracked separately for weights, code and training data.

    ``commercial_ok`` is True only if *all* three are verified permissive,
    False if any is verified restrictive, None if unresolved.
    """

    weights: str
    code: str
    data: str
    commercial_ok: bool | None
    verified_on: str
    sources: tuple[str, ...] = ()
    notes: str = ""


@dataclass(frozen=True)
class SynthesisRequest:
    text: str
    reference_audio: Path
    reference_text: str | None = None
    seed: int | None = None
    language: str = "fa"
    params: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class SynthesisResult:
    audio: Sequence[float]
    sample_rate: int
    generation_seconds: float
    meta: dict[str, Any] = field(default_factory=dict)

    @property
    def audio_seconds(self) -> float:
        return len(self.audio) / self.sample_rate if self.sample_rate else 0.0


class TTSEngine(abc.ABC):
    name: str
    license: EngineLicense
    is_test_double: bool = False

    @abc.abstractmethod
    def load(self) -> None: ...

    @abc.abstractmethod
    def synthesize(self, request: SynthesisRequest) -> SynthesisResult: ...

    def unload(self) -> None:  # optional
        return None
