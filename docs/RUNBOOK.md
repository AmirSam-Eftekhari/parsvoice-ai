# Runbook (your machine, local only, no cloud)

1. Environment (isolated; Audio8 needs transformers 4.57.x):
   ```
   py -3.12 -m venv .venv-audio8 && .venv-audio8\Scripts\activate     # Linux/macOS: python3 -m venv ... && source ...
   pip install -r envs/audio8/requirements.txt
   pip install torch          # or the build from pytorch.org matching your driver; my dry-run resolved 2.15.0 (CUDA 13 libs)
   pip install -e .
   python scripts/check_hardware.py --out benchmarks/results/hardware.json     # must exit 0 (sm_120 + real bf16 matmul)
   ```
2. Pin and review (Gate 1, items 7-8):
   ```
   python scripts/pin_revisions.py                  # writes model_revision
   python scripts/review_remote_code.py             # downloads code files only; READ them
   # then edit envs/audio8/revisions.json: "remote_code_reviewed_at": "<date>"   (a human sign-off; never automatic)
   python scripts/verify_snapshot.py --allow-download   # static checks of the pinned snapshot; runs nothing from it
   ```
3. Consent + smoke test (one consented speaker, 5-10 s clean clip, exact transcript in ref.txt):
   ```
   python scripts/make_consent.py ref.wav --speaker-name "..." --scope "portfolio demo, no redistribution" --confirm-consent
   python scripts/run_benchmark.py --smoke --reference ref.wav --reference-text-file ref.txt --consent ref.consent.json
   ```
4. Full one-minute run (add ASR/similarity once their licenses/revisions are pinned):
   ```
   python scripts/run_benchmark.py --reference ref.wav --reference-text-file ref.txt --consent ref.consent.json --asr-revision <sha>      # --embedder (ECAPA) is disabled until its licence review is complete
   python scripts/pass_fail_report.py benchmarks/results/<run>/report.json
   ```
5. Human ratings: fill `human_pronunciation_annotations.csv` (>=2 native raters) and `human_naturalness_ratings.csv`,
   score with `parsvoice.eval.score_annotations` / `score_ratings`.
Weights download into your local Hugging Face cache; do not commit or share them. benchmarks/results/ is git-ignored.
