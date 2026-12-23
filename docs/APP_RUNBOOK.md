# ParsVoice AI — Local UI Runbook

## Install

Use the already prepared isolated environment. From the repository root:

```powershell
P:\.venv-audio8\Scripts\python.exe -m pip install -e ".[app]"
```

## Launch

```powershell
$env:PYTHONPATH = "src"
P:\.venv-audio8\Scripts\python.exe .\app.py
```

Open `http://127.0.0.1:7860`. The app only binds to loopback (`--host` accepts only `127.0.0.1`/`localhost`),
and `share=False` is explicit. Add `--no-browser` to skip opening a tab, `--port N` to change the port.
Telemetry is disabled (`GRADIO_ANALYTICS_ENABLED=False`) and the theme uses system fonts only.

## Workflow

1. **Engine bar (top).** Three steps are shown separately: *security gate* → *model load* → *ready*.
   While `remote_code_reviewed_at` is empty the gate step is red and **loading stays disabled**; the app only
   reads that field and never writes it. Press **بارگذاری موتور** only when the gate step is green.
   Failures (CUDA missing, snapshot rejected, out of memory…) are explained in Persian with the raw
   exception under *جزئیات فنی*.
2. **Text (step 1).** Up to 2000 characters (UI guard). The counter, the normalized text and the exact
   chunks (≤150 characters each) update as you type.
3. **Reference voice (optional).** Leave empty for generation without voice cloning. If you add a file
   (WAV/FLAC/OGG) you must also give the exact transcript and the JSON of a consent record whose SHA-256
   matches that file; a live checklist shows which requirement fails and why.
4. **Settings.** Number style, seed, and (advanced) temperature, top-p, top-k, max frames. These values are
   applied to the engine for that run only; defaults come from the engine's `SamplingParams`.
5. **Generate.** The button is enabled only when the engine is ready, the text is valid and the reference
   inputs (if any) pass. Progress is shown per chunk. A WAV is written to `outputs/`; the output card shows
   the player, real metrics, the saved path (copyable), *open folder* and a list of recent files.
   If a chunk hit *Max frames* before finishing, a warning says the audio may be cut short.

## Safety and scope

- This app does not set `remote_code_reviewed_at`, alter revision pins, or bypass `require_ready()`.
- `commercial_ok` remains unresolved. This app is not a public deployment or license clearance.
- Do not use a third party's voice without documented permission.
- Label generated audio as synthetic when presenting it.
- No model weights or Hugging Face cache files are included in this repository.

## Known limits

- Real-time metrics are those the engine reports; nothing is estimated except the explicitly labelled RTF
  (model time ÷ audio time) and the Max-frames → seconds hint taken from a code comment.
- Gradio's built-in upload drop-zone text is localized by Gradio, not by this app.
- *Open output folder* uses the OS file manager (`os.startfile` / `open` / `xdg-open`) on the fixed `outputs/` path only.
- Uploads are capped at 50 MB by Gradio (`max_file_size`).
- Gradio 5 requests one optional script from cdnjs for iframe embedding; use Gradio 6 for zero external requests.
