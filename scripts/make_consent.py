"""Create a consent record bound to a reference recording (SHA-256).
The speaker must have agreed; --confirm-consent is an explicit attestation by the operator.
    python scripts/make_consent.py ref.wav --speaker-name "Name" --scope "portfolio demo" --confirm-consent
"""
import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from parsvoice.consent import ConsentRecord  # noqa: E402
from parsvoice.consent.record import sha256_file  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("reference", type=Path)
ap.add_argument("--speaker-name", required=True)
ap.add_argument("--scope", required=True)
ap.add_argument("--confirm-consent", action="store_true")
ap.add_argument("--out", type=Path)
a = ap.parse_args()
if not a.confirm_consent:
    sys.exit("refusing: pass --confirm-consent only if the speaker has given documented consent")
rec = ConsentRecord(a.speaker_name, True, a.scope, sha256_file(a.reference), datetime.now(timezone.utc).isoformat())
out = a.out or a.reference.with_suffix(".consent.json")
out.write_text(rec.to_json(), "utf-8")
print("wrote", out)
