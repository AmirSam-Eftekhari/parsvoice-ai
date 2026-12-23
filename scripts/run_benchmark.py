"""Smoke test and full one-minute benchmark for the EXPERIMENTAL Audio8 adapter.

    # 1) hardware gate, 2) short smoke test, 3) full one-minute run
    python scripts/check_hardware.py
    python scripts/run_benchmark.py --smoke --reference ref.wav --reference-text-file ref.txt --consent ref.consent.json
    python scripts/run_benchmark.py --reference ref.wav --reference-text-file ref.txt --consent ref.consent.json \
        --asr-revision <whisper-commit-sha>

Weights are downloaded by Transformers from the model's own repository into your local HF cache
(about 1.2 GB for the 0.6B model in bf16). Nothing is redistributed. Local run only; no cloud.
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "src"))
sys.path.insert(0, str(root / "scripts"))

from parsvoice.consent import ConsentRecord  # noqa: E402
from parsvoice.engines.audio8 import Audio8PersianEngine, Revisions, TransformersBackend  # noqa: E402
from parsvoice.eval import BenchmarkConfig, run_benchmark  # noqa: E402
from parsvoice.eval.wavio import read_wav  # noqa: E402
from parsvoice.normalize import NormalizerConfig  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--smoke", action="store_true", help="short text, no pass/fail on duration")
    ap.add_argument("--text-file", type=Path)
    ap.add_argument("--reference", type=Path, required=True)
    ap.add_argument("--reference-text-file", type=Path, required=True)
    ap.add_argument("--consent", type=Path, required=True)
    ap.add_argument("--revisions", type=Path, default=root / "envs/audio8/revisions.json")
    ap.add_argument("--asr-revision", help="commit sha of the ASR model; omit to skip ASR metrics")
    ap.add_argument("--embedder", action="store_true",
                    help="ECAPA speaker similarity. DISABLED in code until its data/licence review is complete")
    ap.add_argument("--ecapa-revision", help="40-hex commit of the ECAPA repo (only used if the gate is opened)")
    ap.add_argument("--reviewed-report", type=Path,
                    help="JSON from review_remote_code.py; binds executed .py files to the reviewed sha256 values "
                         "(default: reviews/audio8/report.json if it exists)")
    ap.add_argument("--local-files-only", action="store_true", help="never touch the network (cache must be complete)")
    ap.add_argument("--seed", type=int, default=1234)
    ap.add_argument("--decimal-style", default="compact", choices=["standard", "compact"])
    ap.add_argument("--out", type=Path)
    ap.add_argument("--skip-hardware-check", action="store_true")
    a = ap.parse_args()

    if not a.skip_hardware_check:
        import check_hardware
        hw = check_hardware.check()
        if not hw["ok"]:
            print("hardware gate failed:", hw.get("reason"))
            print(json.dumps(hw["checks"], indent=2))
            return 2

    text_file = a.text_file or root / "benchmarks/data" / ("smoke_fa.txt" if a.smoke else "one_minute_fa.txt")
    label = ("smoke" if a.smoke else "one_minute") + "_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = a.out or root / "benchmarks/results" / label
    consent = ConsentRecord.from_json(a.consent.read_text("utf-8"))

    revisions = Revisions.from_file(a.revisions)
    reviewed = a.reviewed_report
    if reviewed is None and (root / "reviews/audio8/report.json").is_file():
        reviewed = root / "reviews/audio8/report.json"
    print("reviewed-code hash binding:", f"ENABLED ({reviewed})" if reviewed else "DISABLED (no report given)")
    engine = Audio8PersianEngine(TransformersBackend(
        revisions, local_files_only=a.local_files_only, reviewed_report=reviewed))

    asr = embedder = ref_emb = None
    if a.asr_revision:
        from parsvoice.eval.tools import load_whisper_asr
        asr = load_whisper_asr(a.asr_revision)
    if a.embedder:
        from parsvoice.eval.tools import EvalToolDisabledError, load_ecapa_embedder
        try:
            embedder = load_ecapa_embedder(a.ecapa_revision, local_files_only=a.local_files_only)
        except EvalToolDisabledError as e:
            print("refusing --embedder:", e)
            return 2
        ref_audio, ref_sr = read_wav(a.reference)
        ref_emb = embedder(ref_audio, ref_sr)

    cfg = BenchmarkConfig(seed=a.seed, run_label=label,
                          min_duration_s=0.0 if a.smoke else 50.0, max_duration_s=1e9 if a.smoke else 70.0)
    report = run_benchmark(
        engine, text_file.read_text("utf-8"), a.reference, a.reference_text_file.read_text("utf-8").strip(), consent, out,
        asr=asr, embedder=embedder, reference_embedding=ref_emb,
        normalizer_config=NormalizerConfig(decimal_style=a.decimal_style), config=cfg)
    print(json.dumps({"timing": report["timing_resources"], "pass_fail": report["pass_fail"]}, indent=2, ensure_ascii=False))
    print("outputs in", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
