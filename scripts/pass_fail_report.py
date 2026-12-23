"""Render a concise pass/fail markdown report from a benchmark report.json."""
import json
import sys
from pathlib import Path

r = json.loads(Path(sys.argv[1]).read_text("utf-8"))
t = r["timing_resources"]
lines = [f"# Pass/fail report: {r['label']}", "",
         f"Engine: `{r['engine']['name']}` (experimental={r['engine']['experimental']}, test_double={r['engine']['is_test_double']})",
         f"Production eligible: **{r['production_eligible']}**; public demo allowed: **{r['public_demo_allowed']}**", "",
         "| Check | Status |", "|---|---|"]
lines += [f"| {k} | {v} |" for k, v in r["pass_fail"].items()]
fmt = lambda v, f="{:.3f}": "null" if v is None else f.format(v)  # noqa: E731
lines += ["", "## Measurements (null = not measured)",
          f"- audio: {fmt(t['audio_seconds'],'{:.1f}')} s in {t['chunks']} chunks; generation total {fmt(t['generation_seconds_total'],'{:.2f}')} s; RTF {fmt(t['rtf'])}",
          f"- first-chunk latency {fmt(t['first_chunk_latency_s'],'{:.2f}')} s; model load {fmt(t['load_seconds'],'{:.1f}')} s; peak VRAM {fmt(t['peak_vram_mb'],'{:.0f}')} MB"]
a = r.get("automated_asr")
if a:
    lines.append(f"- ASR (automated): CER {a['cer']:.4f}; omitted>= {a['omitted_count_lower_bound']}; repeated>= {a['repeated_count_lower_bound']}")
s = r.get("automated_speaker")
lines.append(f"- speaker similarity (automated): {fmt(s and s['cosine_similarity'])}")
lines.append(f"- human pronunciation error rate: {fmt(r['human']['pronunciation_error_rate'])}; naturalness MOS: {fmt(r['human']['naturalness_mos'])}")
print("\n".join(lines))
