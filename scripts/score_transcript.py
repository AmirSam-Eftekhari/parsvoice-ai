"""Score an ASR transcript against the reference text.

    python scripts/score_transcript.py --reference ref.txt --hypothesis asr.txt [--normalize]
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from parsvoice.eval import score_transcript  # noqa: E402
from parsvoice.normalize import normalize_text  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reference", type=Path, required=True)
    ap.add_argument("--hypothesis", type=Path, required=True)
    ap.add_argument("--normalize", action="store_true", help="normalize the reference first")
    a = ap.parse_args()
    ref = a.reference.read_text(encoding="utf-8")
    if a.normalize:
        ref = normalize_text(ref)
    s = score_transcript(ref, a.hypothesis.read_text(encoding="utf-8"))
    print(json.dumps({
        "ref_words": s.ref_words, "wer": s.wer, "cer": s.cer,
        "omitted_count": s.omitted_count, "omitted_words": s.omitted_words,
        "repeated_count": s.repeated_count, "repeated_events": s.repeated_events,
        "substitutions": s.substitutions, "inserted_words": s.inserted_words,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
