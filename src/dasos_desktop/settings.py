"""Per-user settings in a JSON file. Location: %APPDATA%\\DASOS on Windows; overridable with
DASOS_CONFIG_DIR (used by tests). Qt-free."""

from __future__ import annotations

import json
import os
from pathlib import Path

DEFAULTS = {"recent_files": [], "width_mm": 60.0, "k_colors": 6, "profile": "cotton_stable",
            "show_artwork": True, "show_hoop": True, "show_arrows": True}
MAX_RECENT = 10


def config_dir() -> Path:
    override = os.environ.get("DASOS_CONFIG_DIR")
    if override:
        return Path(override)
    base = os.environ.get("APPDATA")
    if base:
        return Path(base) / "DASOS"
    return Path.home() / ".config" / "dasos"


def load() -> dict:
    p = config_dir() / "settings.json"
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        data = {}
    return {**DEFAULTS, **{k: v for k, v in data.items() if k in DEFAULTS}}


def save(settings: dict) -> None:
    d = config_dir()
    d.mkdir(parents=True, exist_ok=True)
    (d / "settings.json").write_text(json.dumps(settings, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def add_recent(settings: dict, path: str) -> dict:
    recent = [p for p in settings.get("recent_files", []) if p != path]
    settings["recent_files"] = ([path] + recent)[:MAX_RECENT]
    return settings
