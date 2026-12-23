# License audit (Phase 2 update)

Audit date: 2026-12-16. Sources: files read from the upstream GitHub repositories (cloned at the
commits below), Hugging Face model/dataset cards, PyPI metadata, and arXiv:2610.14776.
Cards and READMEs are claims by uploaders, not legal advice. The sandbox that produced this audit
could not reach huggingface.co directly (only search-engine snapshots of pages), so every
"card says" item must be re-read at the pinned revision on your machine.

**Policy:** weights, code, training data and dependencies are judged separately. `commercial_ok` is
`True` only when all are verified permissive. **It remains `None` for Audio8-Persian.**

## Gate 1: Audio8-Persian closure checklist

| # | Item | Result | Status |
|---|---|---|---|
| 1 | Upstream `NOTICE` (Edge0-AI/Audio8_TTS @ `7ccb2fa2`) | Contains one sentence: architecture "inspired by the DualAR design used in Fish Audio S2 Pro". No third-party code notices. **But** the technical report's acknowledgements say the Fish Audio S2 implementations "underpin much of our training and inference code". License of that code was not checked. | **OPEN**: confirm Fish-derived code terms |
| 2 | Upstream repo license | Apache-2.0 (LICENSE read). 0.6B releases are Apache-2.0. **The 0.1B checkpoint uses a different "Audio8 Community License v1.0"** (royalty-free commercial use only below US$2M annual revenue incl. affiliates). Never use the 0.1B family. | OK for 0.6B |
| 3 | Base-model training data | Paper: SFT on "cleaned Emilia and YODAS2 with a private collection". Original Emilia = **CC BY-NC 4.0**; Emilia-YODAS = CC BY 4.0. The paper does not say which Emilia portion was used; the private collection is undisclosed. Slow-branch backbone is Qwen2.5-0.5B (license believed Apache-2.0, not re-verified). Codec training data not documented. | **OPEN**: needs written statement from Edge0; whether NC-trained weights are encumbered is a legal question |
| 4 | Persian fine-tune data | Mana-TTS CC0-1.0 and GPTInformal-Persian CC0-1.0 (dataset cards; Mana paper). Authors ask data not be used to imitate speakers maliciously. | OK |
| 5 | `ard9/Audio8-Persian-TTS` | Apache-2.0 LICENSE + NOTICE read (commit `7daf6d84`). NOTICE says codec/tokenizer/model code are redistributed unchanged from upstream. Its separate Kurdish model is CC BY-NC (irrelevant to Persian, never use it). | OK (code) |
| 6 | `num2fawords` | PyPI metadata: **GNU GPL v3**. Required by that repo's `normalize_fa`. We do not install or import it: our own normalizer replaces it (`parsvoice.normalize`, no dependencies). | Avoided |
| 7 | Pinned revisions | GitHub commits pinned (see `envs/audio8/revisions.json`). Python deps pinned from a dry-run resolve (`envs/audio8/requirements.txt`; torch deliberately unpinned, must be chosen per driver). **HF model revision NOT pinned**: run `scripts/pin_revisions.py`. | **OPEN** (one command) |
| 8 | `trust_remote_code` review | The modelling/processing code is **not in either GitHub repo**; it ships inside the Hugging Face model repo. It has **not been read**. Tooling: `scripts/review_remote_code.py` downloads code files only, hashes them, runs an AST triage (`parsvoice.audit`). A human must read the files, then set `remote_code_reviewed_at`. The adapter refuses to load until then. | **OPEN** (needs your machine + a reader) |
| 9 | ASR eval model | Whisper large-v3-turbo: "MIT" per a third-party README only. Not verified at source; Whisper training data undisclosed. | **OPEN** |
| 10 | Speaker-embedding eval model | `speechbrain/spkrec-ecapa-voxceleb`: Apache-2.0 on the model card (read). Trained on VoxCeleb1+2; VoxCeleb terms not reviewed. Evaluation-only, never shipped. | PARTIAL |

Result: **`commercial_ok=None`** (items 1, 3, 7, 8 block it; 9 and 10 block the evaluation toolchain's clearance).
No weights are bundled or redistributed by this repo. No public demo may use this model.

## Other models audited

| Model | Verdict |
|---|---|
| Thomcles/Chatterbox-TTS-Persian-Farsi and Reza2kn/Gooya-Bozorg-v1.5 | **REJECTED**: CC-BY-NC-4.0 weights. |
| C1Tech/VibeVoice_Persian_TTS | **UNRESOLVED / not production**: metadata Apache-2.0 vs. research-only card text; undisclosed data; gated. |
| "Chatterbox Persian Expressive" | No such artifact found. |

See `docs/CANDIDATES.md` for the alternatives search.

## Python dependencies
Core package `parsvoice`: standard library only (numpy for evaluation). Isolated Audio8 environment
pins are in `envs/audio8/requirements.txt`; their licenses are **not yet audited** (transformers,
tokenizers, safetensors, huggingface_hub, accelerate, numpy, soundfile are widely used permissive
packages, but this is not verified here). torch is not pinned.

## Update (loading-security patch)
- Item 7: the HF revision is now pinned in `envs/audio8/revisions.json` (`ef86d947...`), and **all** artifacts are loaded
  from that commit (codec previously resolved from `main`; fixed, see LOADING_SECURITY.md).
- Item 8: the remote Python files were collected and statically triaged (only `torch.load(weights_only=True)` flagged);
  `remote_code_reviewed_at` is still `null`: a human sign-off is pending. `commercial_ok` is still `None`.
- Item 10: ECAPA is now disabled in code until its VoxCeleb/licence review is complete.
