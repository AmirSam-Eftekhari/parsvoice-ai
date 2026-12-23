# Alternative Persian zero-shot TTS candidates (search of 2026-12-16)

Verdict columns are separate on purpose. "card says" = taken from the model card/README; **no row
below is cleared**. A candidate is only worth benchmarking after the *data* column is resolved.

| Candidate | Zero-shot cloning / Persian | Weights | Code | Training data | Dependencies | Fits 8 GB (estimate) | Verdict |
|---|---|---|---|---|---|---|---|
| Audio8-TTS-Persian (ArminRahimi) | yes (card: cloning of unseen voices weaker; similarity not measured) | Apache-2.0 (card) | Apache-2.0 (read) | **base: Emilia/YODAS2/private, NC risk**; fine-tune CC0 | HF remote code (unreviewed); avoid GPL `num2fawords` | ~1.2 GB weights bf16 | EXPERIMENTAL, unresolved |
| amirzandi/Chatterbox-Persian-TTS | base Chatterbox cloning; card says it "does not reconstruct a specific speaker", only improves base cloning for Persian | MIT (card) | Resemble Chatterbox MIT (card) | Thomcles/Persian-Farsi-Speech "Apache-2.0" (card). **Provenance of the 417 h unverified; another model trained on the same data is CC-BY-NC** | not checked | T3 ~2.1 GB file + rest (estimate) | SHORTLIST for data verification |
| nimaaaAI/MOSS-TTS-Nano-Persian | zero-shot cloning; Persian officially supported by base (accented out of box) | Apache-2.0 (card) | Apache-2.0 (OpenMOSS card) | fine-tune data and base data **not checked** | pins torch/torchvision per card | 117M model (estimate: well under 2 GB) | SHORTLIST for data verification |
| OmniVoice + Persian adaptation (Merikh) | yes | **CC BY-NC** (README states derived weights non-commercial) | Apache-2.0 | Common Voice + Neyshekar CC0 | Higgs tokenizer under Boson community license | n/a | **REJECTED** |
| F5-TTS (base and community Persian) | yes | **CC BY-NC 4.0** (README) | MIT | Emilia-based | n/a | n/a | **REJECTED** |
| ParsVoice-XTTS (XTTS-v2 fine-tune) | yes | **CPML** (restricts commercial use) | n/a | ParsVoice corpus | n/a | n/a | **REJECTED** |
| Genpio Voices | zero-shot; Persian support not verified | gated; commercial terms by contacting vendor | Apache-2.0 architecture | "publicly documented corpora" (not reviewed) | n/a | n/a | Not eligible (no public commercial grant) |
| Pocket-TTS Farsi, MOSS-TTS (large), Fish S2 Pro, Higgs TTS 3, LongCat-AudioDiT | evaluated by a third party for Persian | not checked | not checked | not checked | not checked | not checked | Not assessed; Higgs tokenizer carries a community license |

## Useful independent evidence (third-party, self-reported, single listener; not ours)
github.com/Ahmadreza-Merikh/voice-cloning compared ~10 open models for Persian and reports that a Persian
text front-end (ezafe marks, homograph vowels, number verbalisation) reduced blind-heard mispronunciations
(16 -> 3 of 165 words after training with ezafe-marked transcripts) and that **CER is more trustworthy than WER
for Persian** (real human speech scored 37.4% WER vs 7.8% CER because compound spacing varies). We therefore
treat CER as the headline ASR metric and report word-level metrics under two tokenizations.

## Next step for this table
Resolve the **data** column for the two shortlisted rows (dataset card + original source terms), then repeat the
Gate-1 checklist. Until then they are not implemented as engines (catalogue stubs only, `commercial_ok=None`).
