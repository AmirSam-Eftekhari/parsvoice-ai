"""Download ONLY the code/config files of the pinned model revision (no weights), hash them and
run the AST triage scan. A human must then read the files; set remote_code_reviewed_at afterwards.
    python scripts/review_remote_code.py [--out reviews/audio8]
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "src"))
from parsvoice.audit import scan_python_source  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=root / "reviews/audio8")
    a = ap.parse_args()
    rev = json.loads((root / "envs/audio8/revisions.json").read_text("utf-8"))
    if not rev.get("model_revision"):
        print("pin the revision first: python scripts/pin_revisions.py")
        return 2
    from huggingface_hub import snapshot_download
    d = Path(snapshot_download(rev["model_repo"], revision=rev["model_revision"],
                               allow_patterns=["*.py", "*.json", "*.md", "LICENSE*", "NOTICE*"]))
    files = sorted(p for p in d.rglob("*") if p.is_file())
    report = {"repo": rev["model_repo"], "revision": rev["model_revision"], "files": [], "findings": []}
    for p in files:
        raw = p.read_bytes()
        report["files"].append({"path": str(p.relative_to(d)), "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)})
        if p.suffix == ".py":
            report["findings"] += [f.__dict__ for f in scan_python_source(raw.decode("utf-8", "replace"), str(p.relative_to(d)))]
        if p.name == "config.json":
            cfg = json.loads(raw)
            report["auto_map"] = cfg.get("auto_map")
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "report.json").write_text(json.dumps(report, indent=2), "utf-8")
    print(f"{len(files)} files, {len(report['findings'])} triage findings -> {a.out/'report.json'}")
    print("Now READ every .py file in", d, "before recording remote_code_reviewed_at.")
    return 0

if __name__ == "__main__":
    sys.exit(main())
