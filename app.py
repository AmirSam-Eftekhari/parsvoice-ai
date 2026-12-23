"""ParsVoice AI: local-only Persian speech studio.

Run:  python app.py            (binds to 127.0.0.1 only; Gradio sharing is not supported)
Opts: --port 7860  --no-browser
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")  # no telemetry (local-only app)
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from parsvoice.ui.studio import LOCAL_HOSTS, build_studio  # noqa: E402


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="ParsVoice AI local studio (no public sharing).")
    parser.add_argument("--host", default="127.0.0.1", choices=LOCAL_HOSTS)
    parser.add_argument("--port", type=int, default=7860)
    parser.add_argument("--no-browser", action="store_true", help="do not open a browser tab on start")
    args = parser.parse_args(argv)
    studio, demo = build_studio(ROOT)
    studio.launch(demo, host=args.host, port=args.port, inbrowser=not args.no_browser)


if __name__ == "__main__":
    main()
