# PARSVOICE AI

Persian zero-shot voice cloning demo with a model-swappable architecture, a Persian text
normalizer, long-form chunking, consent and disclosure safeguards, and an evaluation harness.

**Status: Phase 2 tooling complete; no model has been run and no quality result exists yet** (see docs/PHASE2_REPORT.md). The only candidate engine (Audio8-Persian) is EXPERIMENTAL and not cleared for commercial use.

```
src/parsvoice/
  normalize/  Persian normalizer (numbers, dates, times, phones, currency, mixed fa/en, ZWNJ, punctuation, ambiguity flags)
  chunking/   sentence-aware splitter with a no-lost-words guarantee
  engines/    TTSEngine interface, license-gated catalogue (Audio8 / Chatterbox / VibeVoice)
  consent/    consent record bound to the reference file's SHA-256
  safety/     disclosure text, watermark hook (Phase 2)
  eval/       WER/CER, omitted/repeated words, similarity, RTF, audio checks, benchmark runner, human-rating scoring
  audit/      AST triage scanner for trust_remote_code files
scripts/      check_hardware, pin_revisions, review_remote_code, make_consent, run_benchmark, pass_fail_report
envs/audio8/  isolated environment pins + revisions.json
tests/        388 passed, 1 skipped in the latest full test run; includes golden normalizer cases (tests/golden/normalize_cases.py)
benchmarks/   one-minute passage + pronunciation probes
docs/         LICENSE_AUDIT, CANDIDATES, BENCHMARK_PROTOCOL, VRAM_FEASIBILITY, RUNBOOK, PHASE2_REPORT, LOADING_SECURITY
```

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest
```

## Responsible use
Only clone voices with the speaker's documented consent (`parsvoice.consent`). Always
disclose synthetic audio (`parsvoice.safety`). Do not use for impersonation, fraud or
misinformation. The CC0 training datasets' authors ask that their speakers' voices not be
imitated maliciously.

## Licensing
Model choice is gated by `docs/LICENSE_AUDIT.md`. Project license: to be chosen by the
repository owner.

## Normalizer notes and limits
- Output is idempotent and contains no digits. Heteronyms (e.g. مرد, شیر) are *flagged*, not guessed.
- Pronunciation overrides should be respellings; many TTS tokenizers ignore diacritics.
- Tanwin/short-vowel marks are stripped (عمداً -> عمدا).
- Unknown Latin words are kept and warned about (`unknown_latin="keep"|"drop"|"error"`).
- Ezafe and short-vowel prediction (G2P) are out of scope for Phase 1.

## Local showcase UI

Install the optional UI dependencies into the isolated Audio8 environment:

```powershell
P:\.venv-audio8\Scripts\python.exe -m pip install -e ".[app]"
P:\.venv-audio8\Scripts\python.exe app.py
```

Open `http://127.0.0.1:7860`. The app binds to localhost and hard-disables Gradio sharing.
Options: `--port 7860`, `--no-browser`. See `docs/APP_RUNBOOK.md` for the studio workflow and
`docs/UI_SECURITY_REPORT.md` / `docs/UI_TEST_REPORT.md` for what the redesign preserved and how it was tested.

The studio is a dark, RTL-first Persian workspace: live text/limit counter, normalization and chunk
preview, optional reference-voice checklist (audio / transcript / consent), generation settings that
reach the engine, an audio-first output card with runtime metrics (duration, model time, RTF,
peak VRAM when CUDA reports it) and a one-click way to open `outputs/`. The UI was tested with a
Fake Engine on Gradio 5 and 6; these tests validate the interface and integration path, not real
Audio8 synthesis or GPU performance. Gradio 6 is recommended: Gradio 5's own page template requests
one optional script from cdnjs; Gradio 6 makes no external requests.
Generated WAV files are saved under `outputs/`. A reference recording requires a matching
`.consent.json` record; paste that record's JSON into the consent field. The model's existing
revision and remote-code review gates are intentionally unchanged: the UI cannot bypass them.

This UI is a private local interface, not evidence that Audio8 has been legally cleared for
commercial use or public distribution. No model weights are bundled.
