"""Consent record bound to a specific reference recording by SHA-256."""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path


class ConsentError(ValueError):
    pass


@dataclass(frozen=True)
class ConsentRecord:
    speaker_name: str
    consent_given: bool
    scope: str  # e.g. "portfolio demo; no redistribution of generated audio"
    reference_sha256: str
    recorded_at: str  # ISO 8601

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, indent=2)

    @classmethod
    def from_json(cls, s: str) -> "ConsentRecord":
        return cls(**json.loads(s))


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def validate_consent(record: ConsentRecord, reference_audio: Path) -> None:
    """Raise ConsentError unless the record is complete and matches the file."""
    if not record.consent_given:
        raise ConsentError("speaker consent not given")
    if not record.speaker_name.strip():
        raise ConsentError("speaker name is required")
    if not record.scope.strip():
        raise ConsentError("consent scope is required")
    try:
        datetime.fromisoformat(record.recorded_at)
    except ValueError as e:
        raise ConsentError(f"recorded_at is not ISO 8601: {record.recorded_at!r}") from e
    reference_audio = Path(reference_audio)
    if not reference_audio.is_file():
        raise ConsentError(f"reference audio not found: {reference_audio}")
    if sha256_file(reference_audio) != record.reference_sha256:
        raise ConsentError("consent record does not match this reference recording")
