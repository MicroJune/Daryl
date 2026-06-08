"""Filesystem paths used by the application."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "TypeLess"


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def bundle_root() -> Path:
    """Return the root that contains bundled runtime assets."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return project_root()


def bundled_model_dir() -> Path:
    override = os.environ.get("TYPELESS_MODEL_DIR")
    if override:
        return Path(override).expanduser().resolve()
    return bundle_root() / "assets" / "models" / "sensevoice-small"


def bundled_whisper_model_dir() -> Path:
    override = os.environ.get("TYPELESS_WHISPER_MODEL_DIR")
    if override:
        return Path(override).expanduser().resolve()
    return bundle_root() / "assets" / "models" / "whisper-base"


def bundled_vosk_model_dir() -> Path:
    override = os.environ.get("TYPELESS_VOSK_MODEL_DIR")
    if override:
        return Path(override).expanduser().resolve()
    return bundle_root() / "assets" / "models" / "vosk-cn"


def user_data_dir() -> Path:
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or os.environ.get("LOCALAPPDATA")
        if base:
            return Path(base) / APP_NAME
    base = os.environ.get("XDG_CONFIG_HOME")
    if base:
        return Path(base) / "typeless"
    return Path.home() / ".config" / "typeless"


def user_cache_dir() -> Path:
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        if base:
            return Path(base) / APP_NAME / "Cache"
    base = os.environ.get("XDG_CACHE_HOME")
    if base:
        return Path(base) / "typeless"
    return Path.home() / ".cache" / "typeless"
