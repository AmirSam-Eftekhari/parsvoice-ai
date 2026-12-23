# Changelog

## UI redesign — local Persian studio

### Added
- `src/parsvoice/ui/` package: `logic.py` (validation, engine runtime, synthesis orchestration; no Gradio import),
  `render.py` (escaped HTML fragments), `style.py` (design system), `studio.py` (Gradio layout and events).
- Dark-first RTL design system: charcoal/midnight surfaces, violet→cyan accent used sparingly, system font
  stack (Vazirmatn if installed, else Segoe UI/Tahoma), responsive layouts, reduced-motion support.
- Engine bar with separate *security gate / model load / ready* states, GPU line only when torch/nvidia-smi report one.
- Live character counter and limit (`MAX_INPUT_CHARS = 2000`, new UI guard), normalization preview, chunk list,
  normalizer warnings and pronunciation ambiguities.
- Optional reference-voice checklist (audio, transcript, consent) using the engine's own validators, with plain-Persian
  messages and the original English diagnostic under *جزئیات فنی*.
- Audio-first output card: player, duration, total time, model time, RTF, chunk count, sample rate, peak VRAM
  (only if reported), base seed, saved path with copy, *open output folder*, recent outputs.
- Per-chunk progress, inline error cards, truncated-generation warning (`finished is False`).
- Mobile layout re-ordered by CSS (text → voice → settings → preview → sticky generate bar → output).
- Tests: `tests/test_ui_logic.py` (51), `tests/test_ui_app.py` (10, skipped without Gradio).
- `docs/UI_SECURITY_REPORT.md`, `docs/UI_TEST_REPORT.md`.

### Fixed
- **Sampling sliders did nothing.** The old UI built `SamplingParams` but the engine reads `engine.sampling`, so
  temperature/top-p/top-k/max-frames were ignored. They are now applied under a generation lock and restored afterwards
  (engine code untouched).
- **Gradio 5 crash:** the old `launch(theme=, css=)` call only exists in Gradio 6; placement now follows the installed version.
- Engine load errors were raised into Gradio toasts; they are now caught and explained.
- Concurrent generate clicks could overlap; generation is serialized (queue + lock).
- Output names were second-resolution and could collide; names are now unique and verified to stay in `outputs/`.
- Reference formats the engine rejects (e.g. MP3) are now flagged before generation.
- Output samples are clipped to [-1, 1] before WAV writing.
- The default Gradio theme loaded Google Fonts and analytics were on; both are now off.

### Changed
- `app.py` is now a thin launcher (`--host` limited to loopback, `--port`, `--no-browser`).
- Reference audio uploads limited to 50 MB (Gradio `max_file_size`).

### Not changed
- Everything under `src/parsvoice/engines`, `consent`, `normalize`, `chunking`, `safety`, `eval`, `envs/`, `reviews/`, `scripts/`.
