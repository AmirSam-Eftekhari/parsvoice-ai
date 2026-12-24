# License audit (Phase 2 update)

Audit date: 2026-12-23. Sources: files read from the upstream GitHub repositories (cloned at the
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
| 7 | Pinned revisions | GitHub commits and the HF model revision are pinned in `envs/audio8/revisions.json`. The exact HF snapshot is used for all artifacts. Python dependencies are pinned from a dry-run resolve; torch remains deliberately unpinned. | **CLOSED** (revision `ef86d9470f4615245609c00e42a2d4e3ad95f74a`) |
| 8 | `trust_remote_code` review | The four Python remote-code files were read by a human at the pinned revision. Their hashes are recorded in `reviews/audio8/report.json`; `remote_code_reviewed_at` is recorded in `envs/audio8/revisions.json`. Static review identified no malicious behavior in the reviewed source. This is not a guarantee of security. | **CLOSED** (human review recorded 2026-12-23) |
| 9 | ASR eval model | Whisper large-v3-turbo: "MIT" per a third-party README only. Not verified at source; Whisper training data undisclosed. | **OPEN** |
| 10 | Speaker-embedding eval model | `speechbrain/spkrec-ecapa-voxceleb`: Apache-2.0 on the model card (read). Trained on VoxCeleb1+2; VoxCeleb terms not reviewed. Evaluation-only, never shipped. | PARTIAL |

Result: **`commercial_ok=None`** (items 1 and 3 remain blockers for Audio8 commercial clearance; items 9 and 10 remain blockers for evaluation-toolchain clearance).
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
- Item 7: CLOSED. The HF revision is pinned in `envs/audio8/revisions.json` (`ef86d9470f4615245609c00e42a2d4e3ad95f74a`), and all artifacts are loaded from that exact snapshot.
- Item 8: CLOSED. The four Python remote-code files were read by a human; the review timestamp is recorded in `envs/audio8/revisions.json`, and reviewed hashes are recorded in `reviews/audio8/report.json`. Static review is not a security guarantee. `commercial_ok` remains `None` because the licensing blockers are unresolved.
- Item 10: ECAPA is now disabled in code until its VoxCeleb/licence review is complete.
