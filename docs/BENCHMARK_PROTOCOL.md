# Benchmark protocol

No numbers appear anywhere in this repo unless a harness run produced them.
Un-computed metrics are `null`.

## Inputs
- `benchmarks/data/one_minute_fa.txt`: 1-minute passage (171 words after normalization)
  covering dates, clock times, currency, percent, phone numbers, decimals, negatives,
  ranges, mixed Persian/English, acronyms, and two heteronyms (مرد, شیر).
- `benchmarks/data/pronunciation_probes_fa.txt`: short probe sentences.
- A **consented** reference recording (10-20 s, clean, single speaker) with a
  `ConsentRecord` bound to its SHA-256, plus its exact transcript (Audio8 requires it).
- Fixed seeds: 3 seeds x 2 reference speakers (minimum), same text for every engine.

## Pipeline per run
1. Normalize (`parsvoice.normalize`), record warnings/ambiguities.
2. Chunk to <=150 chars (Audio8 card recommends <~150 chars per input).
3. Synthesize each chunk, concatenate, record per-chunk generation time.
4. Independent ASR on the full audio (different model family from the TTS).
5. Score against the **normalized** text sent to the engine.

## Metrics
| Metric | How | Automated |
|---|---|---|
| Omitted words | alignment deletions | yes |
| Repeated words | unexpected adjacent n-gram repeats (n<=3) vs. reference | yes |
| WER / CER | edit distance on ASR transcript | yes |
| Pronunciation errors | per-word CSV, >=2 native raters, labels ok/error/unclear | **human** |
| Speaker similarity | cosine of speaker embeddings (ref vs. generated) | yes (model TBD) |
| Naturalness / prosody | blind MOS, >=10 native listeners, original recording as anchor | **human** |
| Generation time, RTF | wall clock / audio duration | yes |
| Peak VRAM | `torch.cuda.max_memory_allocated` | yes (Phase 2) |

## Caveats stated up front
- ASR errors on Persian inflate WER/CER; report ASR model and run a sanity pass on the
  *recorded reference* to estimate the ASR floor.
- Omitted/repeated counts come from ASR, so an ASR miss can look like an omission.
  Flagged cases get a human re-listen.
- Speaker similarity is only comparable within one embedding model.

## Decision rule
Only engines with `commercial_ok=True` can be selected. Among those, select on
omission/repetition first (hard failures), then WER/CER, similarity, human scores, RTF.


## Phase 2 additions
- **Report sections** (`report.json`): `automated_asr`, `automated_signal`, `automated_speaker`,
  `timing_resources` and `human` are separate; `human.*` stays null until `human_*.csv` annotations exist.
- **Text completeness:** chunking is verified lossless before synthesis (`verify_chunks`); after synthesis,
  per-chunk and full-audio ASR give omitted/repeated counts. Word metrics are computed with ZWNJ split and joined;
  the headline value is the **lower bound** of the two, to avoid blaming the model for Persian spacing differences.
- **Truncation:** a chunk whose engine reports `finished=False` hit the max-frame limit (fail). Unknown -> `not_measured`.
- **Signal checks** (heuristic flags, confirm by listening): clipping, non-finite samples, hard clicks, level/jump
  step at each chunk join, leading/trailing/long internal silence. Thresholds are stored in the report.
- **Latency:** per-chunk and total generation time (CUDA-synchronised), first-chunk latency, load time, RTF;
  **peak VRAM** = `torch.cuda.max_memory_allocated` per chunk (null on CPU).
- **Inter-chunk gap:** 0.18 s of silence, as in the Audio8-Persian reference script; recorded in the report.
- **Normalizer style:** Audio8 run uses `decimal_style=compact` (matches its training normalizer); ZWNJ is removed
  at the engine boundary because that normalizer strips it. Both choices are recorded.
- **Pass/fail** judges only hard invariants. Quality metrics (CER, similarity, MOS) are reported, not thresholded.
- **Two-speaker benchmark:** repeat the full run per speaker x 3 seeds once the second consented recording exists.
