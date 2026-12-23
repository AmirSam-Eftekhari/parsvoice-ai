"""Pronunciation errors need human judgement; ASR cannot see them reliably.

Workflow: generate a per-word CSV template from the reference text, have >=2
native Persian listeners label each word (ok / error / unclear), then score.
"""
from __future__ import annotations

import csv
from pathlib import Path

from .metrics import tokenize

LABELS = {"ok", "error", "unclear"}


def make_annotation_template(reference_text: str, path: Path) -> int:
    words = tokenize(reference_text)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["index", "word", "label", "notes"])
        for i, word in enumerate(words):
            w.writerow([i, word, "", ""])
    return len(words)


def score_annotations(path: Path) -> dict[str, float | int]:
    counts = {k: 0 for k in LABELS}
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            label = (row.get("label") or "").strip().lower()
            if label not in LABELS:
                raise ValueError(f"row {row.get('index')}: label must be one of {sorted(LABELS)}, got {label!r}")
            counts[label] += 1
    judged = counts["ok"] + counts["error"]
    return {
        **counts,
        "judged": judged,
        "error_rate": (counts["error"] / judged) if judged else float("nan"),
    }
