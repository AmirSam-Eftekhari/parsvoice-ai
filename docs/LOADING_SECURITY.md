# Model-loading security and revision pinning (Audio8 adapter)

Pinned model: `ArminRahimi/Audio8-TTS-Persian` @ `ef86d9470f4615245609c00e42a2d4e3ad95f74a`
(unchanged; guarded by `test_revisions_must_be_pinned_and_reviewed`).

## Defect found (confirmed from the upstream source you collected)
`ArkttsModel._codec_path()` (modeling_arktts.py lines 739-747) resolves `codec.pth` with
`cached_file(source, codec_filename)` and **no `revision`**, where `source = config._name_or_path`.
transformers 4.57.6 sets `config.name_or_path = pretrained_model_name_or_path` (modeling_utils.py), i.e. the
repo id you passed, never the revision. So the previous adapter (`from_pretrained(repo_id, revision=sha)`)
pinned config/weights/tokenizer/remote code but let the codec come from the hub's default branch (`main`).

## Fix
1. Download the exact commit as a local snapshot (`huggingface_hub.snapshot_download(repo_id, revision=sha)`);
   the returned directory name must equal the SHA.
2. Statically validate it (nothing from it is executed): codec filename is a bare file name and exists;
   every `auto_map` target is a module file inside the snapshot (no `other/repo--module.Class`); no
   pickle-capable files (`.bin .pt .pkl .pickle .ckpt .npy .npz .joblib`, and `.pth` only as the codec; these
   patterns are also excluded from the download); every `.py` keeps `torch.load(..., weights_only=True)`
   and no `allow_pickle`; optionally every `.py` is byte-identical to the files you reviewed
   (`reviews/audio8/report.json`).
3. Load processor and model from the **local directory**, offline (`local_files_only=True`,
   `use_safetensors=True`). Upstream's own branch `local.is_dir() and (local / codec_filename).is_file()` then
   resolves the codec from the snapshot; no hub lookup occurs.
4. Belt and braces: the remote module's `cached_file` is replaced with a guard that raises for anything but
   this snapshot, so a future upstream change cannot silently reach `main`.

## What was checked in the upstream files (static, nothing executed)
- `torch.load(self._codec_path(), map_location="cpu", weights_only=True)` (modeling_arktts.py:768): kept; enforced
  for every future revision by `check_load_calls`.
- `np.load(str(item))` (processing_arktts.py:211): NumPy's default is `allow_pickle=False`; reachable only when a
  `reference_codes` *path string* is passed. Our adapter never passes `reference_codes`; tested.
- No `exec`/`eval`/`subprocess`/`os.system`/network calls (AST triage from your review report; only `torch.load` listed).
- `codec_filename` is read from the remote config.json and joined to the snapshot path upstream with no validation
  (a value like `../x.pth` or an absolute path would escape): now rejected before loading.

## Evaluation tools
- ECAPA (`eval/tools.py`): the old call passed `revision=` to `EncoderClassifier.from_hparams`, which in SpeechBrain 1.1.x
  is not a fetch option (the real mechanism is `fetch_config=FetchConfig(revision=...)`), so nothing was pinned.
  Fixed, requires a 40-hex revision, and the whole tool is **disabled** by `ECAPA_REVIEW_COMPLETE = False`
  (no flag/env override; `--embedder` exits with a refusal). The model's hparams file is executable HyperPyYAML,
  another reason to pin and review before enabling. Pin: `speechbrain==1.1.2`.
- Whisper loader: now refuses non-SHA revisions and passes `use_safetensors=True`.

## Not covered / limits
- Nothing here has been run against the real model, weights or codec. Safetensors availability of the weights is
  unverified (your review downloaded code/config files only); if the repo ships only pickle weights, loading fails
  by design.
- `remote_code_reviewed_at` stays `null` until a human sets it. The hash binding only proves *what* runs equals
  what was collected for review.
- Hugging Face cache symlinks mean path-containment checks cannot use `resolve()` on files; checks are by name.
