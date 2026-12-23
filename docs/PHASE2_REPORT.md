# Phase 2 report: pass/fail against the job requirements

Prepared 2026-12-16. **No model has been run.** The environment that prepared this repo had no GPU, no
PyTorch and no direct access to huggingface.co, and no consented reference recording was available.
Therefore there are **no benchmark numbers, no generated WAVs, no VRAM or latency measurements** in this
delivery. Everything below marked NOT RUN is waiting on your machine; nothing is estimated or invented.

Legend: PASS = verified here (tests/files). FAIL = verified failing. OPEN = blocked. NOT RUN = needs your hardware/data.

## Gates
| Gate | Status | Detail |
|---|---|---|
| 1 License closure | **OPEN** | 4 of 10 items closed; `commercial_ok=None` retained. Blockers: Emilia (CC BY-NC) in base training data, Fish-derived code terms, HF model revision not pinned, remote code unread. See LICENSE_AUDIT.md |
| 2 Alternative candidates | DONE (research) | 2 shortlisted for data verification, 4+ rejected, none cleared. See CANDIDATES.md |
| 3 Audio8 experimental adapter | DONE, UNTESTED vs real model | Isolated behind `TTSEngine`; production gate still rejects it; refuses to load without 40-hex revision + recorded code review; transformers range check; tested with a fake backend only |
| 4 Benchmark runner | DONE, UNTESTED vs real model | per-chunk/total timing, lossless-chunk check, truncation flag, clipping/silence/click/boundary checks, VRAM capture, ASR vs human sections separated, nulls preserved |
| 5 Hardware validation | **NOT RUN** | `scripts/check_hardware.py` written and tested for the no-torch case; sm_120 support unknown until you run it |
| 6 Test data | **NOT RUN** | needs reference #1 + exact transcript (smoke) and reference #2 (two-speaker) |

## Job requirements
| Requirement | Status |
|---|---|
| Evaluate Chatterbox / Audio8 / VibeVoice | Licenses: DONE (Chatterbox fine-tune REJECTED, VibeVoice UNRESOLVED, Audio8 provisional). Technical evaluation: NOT RUN |
| Verify licenses and dependencies | PARTIAL (see Gate 1) |
| Persian normalization | PASS (261 tests incl. ~55 golden cases, exhaustive 0-9999, idempotence, no-digits invariant) |
| Numbers, dates, names, punctuation, mixed fa/en, ambiguity | numbers/dates/times/phones/punctuation/mixed: PASS. Names: Latin names only via lexicon/warning (PARTIAL). Ambiguity: flagged, not resolved; no ezafe/short-vowel G2P (PARTIAL) |
| Long-form without missing/repeated words | Chunker losslessness: PASS (tested). End-to-end audio: NOT RUN |
| Modular Python/PyTorch inference | PASS (interface + isolated adapter); real backend NOT RUN |
| Gradio interface | NOT STARTED: deliberately, no public demo while the only candidate is unresolved. Build against the `TTSEngine` interface once an engine is cleared |
| Automated evaluation, reproducible tests | harness PASS; real measurements NOT RUN |

## Measurements requested for the one-minute test
| Metric | Status | Where it will appear |
|---|---|---|
| Omitted words | NOT RUN | `automated_asr.*omitted*` (ASR-based; confirm by listening) |
| Repeated words | NOT RUN | `automated_asr.*repeated*` |
| Pronunciation errors | NOT RUN (human only) | `human_pronunciation_annotations.csv` -> `score_annotations` |
| Speaker similarity | NOT RUN | `automated_speaker` (ECAPA, comparable only within that model) |
| Generation time / RTF | NOT RUN | `timing_resources` |
| Peak VRAM | NOT RUN | `timing_resources.peak_vram_mb` |
| Naturalness / prosody | NOT RUN (human only) | `human_naturalness_ratings.csv` -> `score_ratings` |
| Clipping / silence / discontinuities | NOT RUN (code PASS in unit tests) | `automated_signal` |

## Responsible use
Consent record bound to the reference file's SHA-256 is enforced before any synthesis (PASS, tested). Disclosure text
is written next to every output (PASS). **Watermark: NOT IMPLEMENTED.** Impersonation safeguards beyond consent
binding (e.g. public-figure matching): NOT IMPLEMENTED.

## Known risks to read before you run
- Audio8-Persian's card: speaker similarity not measured, cloning of unseen voices weaker, MOS 3.32 vs 4.79 for recordings.
  The one-minute clone may simply be poor; that would be a legitimate benchmark result, not a bug.
- Its training normalizer reads decimals without a place-value word and drops ZWNJ; we mirror both at the engine boundary
  (`decimal_style=compact`), which is our inference from their code, not a documented requirement.
- `max_frames=600` (~28 s) per 150-char chunk; `finished=False` marks truncation.
