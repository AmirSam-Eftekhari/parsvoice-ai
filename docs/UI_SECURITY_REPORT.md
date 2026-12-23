# UI security-preservation report

Scope: the redesign only touched `app.py`, added `src/parsvoice/ui/*`, tests and docs. Verified by
`diff -rq original redesigned`: no file under `src/parsvoice/{engines,consent,normalize,chunking,safety,eval}`,
`envs/`, `reviews/` or `scripts/` changed.

| Requirement | Status | Evidence |
|---|---|---|
| `Revisions.require_ready()` | Preserved | Still executed inside `TransformersBackend.load()` (untouched). The UI calls it read-only in `gate_status` to explain state; `test_runtime_default_factory_still_fails_closed` shows `load()` fails closed even if the UI is bypassed. |
| Pinned revision / snapshot validation / cached-file guard | Preserved | Engine layer untouched; `_default_engine_factory` is the original construction (CUDA, `local_files_only=True`, optional reviewed-bytes report). |
| Offline / local-only loading | Preserved | `local_files_only=True` unchanged; no network code added; no remote-code download. |
| `remote_code_reviewed_at` never set by the app | Preserved | Only read. `test_gate_blocked_until_human_review` asserts the file bytes are unchanged; `test_ui_package_has_no_gate_bypasses` scans the UI source. |
| `commercial_ok` | Preserved | Never set; UI states licensing is unresolved. |
| Consent + audio-hash verification | Preserved | `validate_consent` / `validate_reference_audio` are called by the UI checklist, and the engine still enforces them at synthesis. UI disabling is convenience; `generate` re-validates server-side. |
| Existing input limits | Preserved + one addition | Chunk limit = engine `MAX_CHUNK_CHARS`; reference suffix rules unchanged. Added: 2000-char text cap, 50 MB upload cap. |
| Local only | Preserved | `--host` choices are `127.0.0.1`/`localhost`; `Studio.launch` refuses other hosts and forces `share=False`. Tested. |
| No arbitrary filesystem exposure | Preserved | No `allowed_paths`; the player gets in-memory audio; *open folder* takes no user path; output path is asserted inside `outputs/`. |
| No cloud/external services | Preserved | Gradio 6: zero external requests in headless Chromium audit. Gradio 5: its own template requests `cdnjs.cloudflare.com/.../iframeResizer` (pre-existing Gradio behaviour; page works without it). Telemetry disabled; Google Fonts no longer requested. |
| No faked output | Preserved | Metrics come from the engine result; RTF is a labelled derived ratio; no quality scores. |

Residual notes: `os.startfile`/`open`/`xdg-open` is invoked on the fixed outputs directory only. Consent `consent_given` truthiness is the
existing engine behaviour (not changed).
