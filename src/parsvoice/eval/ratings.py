"""Human ratings (naturalness / prosody). Never computed automatically."""
from __future__ import annotations

import csv
import math
import statistics
from pathlib import Path

HEADER = ["rater_id", "naturalness_1_5", "prosody_1_5", "notes"]


def make_ratings_template(path: Path) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerow(HEADER)


def score_ratings(path: Path) -> dict:
    vals: dict[str, list[float]] = {"naturalness_1_5": [], "prosody_1_5": []}
    raters: set[str] = set()
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if not (row.get("rater_id") or "").strip():
                continue
            raters.add(row["rater_id"].strip())
            for k in vals:
                v = float(row[k])
                if not 1 <= v <= 5:
                    raise ValueError(f"{k} must be 1..5, got {v}")
                vals[k].append(v)
    def agg(xs: list[float]) -> dict:
        if not xs:
            return {"n": 0, "mean": None, "sd": None, "ci95": None}
        sd = statistics.stdev(xs) if len(xs) > 1 else None
        ci = 1.96 * sd / math.sqrt(len(xs)) if sd is not None else None
        return {"n": len(xs), "mean": statistics.fmean(xs), "sd": sd, "ci95": ci}
    return {"raters": len(raters), **{k: agg(v) for k, v in vals.items()}}
