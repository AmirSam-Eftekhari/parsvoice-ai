"""Local configuration resolution for the isolated ParsVoice V6 runtime."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

CONFIG_NAME = "config.local.json"

ENV_KEYS = {
    "python": "PARSVOICE_V6_PYTHON",
    "engine_dir": "PARSVOICE_V6_ENGINE_DIR",
    "checkpoint": "PARSVOICE_V6_CHECKPOINT",
    "reference": "PARSVOICE_V6_REFERENCE",
}


def load_v6_settings(project_root: Path) -> dict[str, Path | None]:
    root = Path(project_root).expanduser().resolve()
    config_path = root / CONFIG_NAME
    raw: dict[str, Any] = {}

    if config_path.is_file():
        try:
            loaded = json.loads(config_path.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"Cannot read {config_path}: {exc}") from exc
        if not isinstance(loaded, dict):
            raise ValueError(f"{config_path} must contain a JSON object.")
        raw = loaded

    result: dict[str, Path | None] = {}
    for key, env_name in ENV_KEYS.items():
        value = os.environ.get(env_name) or raw.get(key)
        if value is None or not str(value).strip():
            result[key] = None
            continue
        path = Path(str(value)).expanduser()
        result[key] = (root / path).resolve() if not path.is_absolute() else path.resolve()

    return result
