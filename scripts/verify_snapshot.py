"""Static verification of the pinned model snapshot. Executes NOTHING from the model repo.

Checks directory == pinned commit, codec filename safety, auto_map targets, no pickle weights,
torch.load(weights_only=True) in every .py, and (if a review report is given) that the .py files
are byte-identical to the ones you reviewed.

    python scripts/verify_snapshot.py                       # cache only (local_files_only)
    python scripts/verify_snapshot.py --allow-download      # fetch the pinned commit first
    python scripts/verify_snapshot.py --snapshot-dir <path-to-snapshots/<sha>>
"""
import argparse
import json
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "src"))
from parsvoice.engines.audio8 import (  # noqa: E402
    Revisions, SnapshotValidationError, load_reviewed_hashes, resolve_snapshot, validate_snapshot)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--revisions", type=Path, default=root / "envs/audio8/revisions.json")
    ap.add_argument("--reviewed-report", type=Path)
    ap.add_argument("--snapshot-dir", type=Path)
    ap.add_argument("--allow-download", action="store_true")
    a = ap.parse_args()
    rev = Revisions.from_file(a.revisions)
    if not rev.model_revision:
        print("model_revision is not pinned in", a.revisions)
        return 2
    report = a.reviewed_report or (root / "reviews/audio8/report.json")
    try:
        expected = load_reviewed_hashes(report, rev.model_revision) if report.is_file() else None
        snap = a.snapshot_dir or resolve_snapshot(rev.model_repo, rev.model_revision,
                                                  local_files_only=not a.allow_download)
        info = validate_snapshot(snap, rev.model_revision, expected_hashes=expected)
    except (SnapshotValidationError, OSError, ValueError) as e:
        print("SNAPSHOT NOT OK:", e)
        return 1
    print(json.dumps({**info, "reviewed_report": str(report) if expected is not None else None}, indent=2))
    print("OK (static checks only; this is NOT the human code review and does not set remote_code_reviewed_at)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
