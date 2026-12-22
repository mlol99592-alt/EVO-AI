"""Stable resource and per-user data paths for source and frozen builds."""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP_DIRECTORY_NAME = "EVO AI"


def resource_dir() -> Path:
    """Directory containing bundled read-only resources such as models.json."""
    frozen_root = getattr(sys, "_MEIPASS", None)
    if frozen_root:
        return Path(frozen_root).resolve()
    return Path(__file__).resolve().parents[1]


def user_data_dir() -> Path:
    """Per-user, writable storage; override is intended for tests/portable use."""
    override = os.environ.get("EVO_AI_DATA_DIR")
    if override:
        return Path(override).expanduser().resolve()

    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        return (Path(base) if base else Path.home() / "AppData" / "Local") / APP_DIRECTORY_NAME
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_DIRECTORY_NAME
    base = os.environ.get("XDG_DATA_HOME")
    return (Path(base).expanduser() if base else Path.home() / ".local" / "share") / "evo-ai"


def model_catalog_path() -> Path:
    return resource_dir() / "models.json"


def bundled_ollama_dir() -> Path:
    return resource_dir() / "runtime" / "ollama"
