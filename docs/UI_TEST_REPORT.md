# UI test report (exact results)

Environment: Linux sandbox, Python 3.12.3, Gradio 6.33.1 and 5.50.0 (separate venvs), Chromium via Playwright 1.63.0.
**No GPU, no model weights, no real inference were available.** Anything involving synthesis used a fake engine that returns sine tones.

## Tests actually executed
| Check | Result |
|---|---|
| Baseline (original) suite | 325 passed |
| Full suite, Gradio 6.33.1 | **386 passed** (325 existing + 51 `test_ui_logic.py` + 10 `test_ui_app.py`) |
| Full suite, Gradio 5.50.0 | **386 passed** (99 deprecation warnings: `show_copy_button` → `buttons` in 6.0; handled by version-aware kwargs) |
| `python -m compileall app.py src tests` | OK |
| `ruff check --select F,E9` on new/changed files | clean |
| Original-vs-new diff | only `app.py` changed among existing files; engines/consent/envs/reviews/scripts untouched |

## UI build verification (static + browser, fake engine)
- `build_studio()` builds under Gradio 5 and 6 without warnings (css/head/theme placed per version).
- Headless Chromium on Gradio 6 and 5 at 1440×900, 1100×800, 768×1024, 390×844: `<html dir=rtl>`, dark class set, **no horizontal scroll** at any size; mobile order = text → voice → settings → preview → generate → output (visually inspected screenshots).
- Network audit (all requests listed): Gradio 6 → none external; Gradio 5 → one `cdnjs` iframe-resizer script from Gradio's own template.
- Fake-engine E2E in a real browser on both Gradio versions: generate button disabled → still disabled with text but no engine → *load* → enabled → generate → success card, metrics, saved WAV inside the outputs dir.

## Not verified
- **Real model inference, real GPU load, real VRAM/RTF numbers: not executed.**
- Windows-specific `os.startfile` path, real browsers other than Chromium, screen readers, Vazirmatn rendering (system fonts used).
- Visual QA was by screenshot inspection, not automated pixel tests.
