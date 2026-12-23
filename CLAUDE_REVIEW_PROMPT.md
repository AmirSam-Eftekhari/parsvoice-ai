# Independent review request for Claude

Review this ParsVoice AI patch as a senior Python / ML application engineer. Do not rewrite the
project wholesale. Focus on correctness, security, and a polished private localhost demo.

Files added/changed:
- `app.py`
- `pyproject.toml`
- `README.md`
- `docs/APP_RUNBOOK.md`

Required checks:
1. Validate Gradio API compatibility for the declared `gradio>=5,<7` range.
2. Check that the app binds only to localhost and cannot create a public share URL.
3. Verify that reference-audio consent is validated against the exact file hash and that missing
   or invalid consent blocks voice cloning.
4. Verify chunking, Persian normalization, output WAV writing, and error handling.
5. Verify the app does not bypass `Revisions.require_ready()`, snapshot validation, the cached-file
   guard, or any license gate.
6. Identify GPU dtype / memory issues likely on an 8 GB RTX 5050 Laptop GPU.
7. Check whether any UI field/API is unsupported by Gradio 5 or 6.
8. Run the existing tests and add targeted tests for app logic where practical.

Do not change `remote_code_reviewed_at`, `commercial_ok`, model revision pins, or any gate to force
inference. Do not claim legal clearance. Do not add cloud inference or public deployment.

Return: (a) blocking defects, (b) non-blocking improvements, (c) exact patch diffs, and (d) test
results. Be explicit about anything you could not execute.
