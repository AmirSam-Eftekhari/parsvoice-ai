"""Resolve the exact commit hash of the model repo and write it to envs/audio8/revisions.json.
Run on a machine with network access to huggingface.co (read-only, no token needed for public repos)."""
import json
import sys
from pathlib import Path

PATH = Path(__file__).resolve().parents[1] / "envs/audio8/revisions.json"

def main() -> None:
    from huggingface_hub import HfApi
    d = json.loads(PATH.read_text("utf-8"))
    info = HfApi().model_info(d["model_repo"])
    d["model_revision"] = info.sha
    d["model_license_tag"] = getattr(info, "card_data", None) and info.card_data.get("license")
    PATH.write_text(json.dumps(d, indent=2), "utf-8")
    print(f"{d['model_repo']} @ {info.sha}")

if __name__ == "__main__":
    sys.exit(main())
