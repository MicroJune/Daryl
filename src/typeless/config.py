"""Persisted user configuration."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import logging
from pathlib import Path

from typeless.paths import user_data_dir

LOGGER = logging.getLogger(__name__)


@dataclass
class Config:
    hotkey: str = "ctrl+shift+space"
    polish: bool = False
    polish_model: str = "qwen-plus"
    translate: bool = False
    translate_model: str = "qwen-plus"
    dashscope_api_key: str = ""
    format_mode: str = "normal"

    @classmethod
    def load(cls) -> "Config":
        config = _load_from(_config_file(), cls)
        if config is not None:
            config._sanitize_hotkey()
            return config
        return cls()

    def _sanitize_hotkey(self) -> None:
        if self.hotkey.startswith("mouse:"):
            return
        parts = [p for p in self.hotkey.lower().split("+") if p not in ("escape", "esc")]
        self.hotkey = "+".join(parts) if parts else "ctrl+shift+space"

    def save(self) -> None:
        path = _config_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(asdict(self), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )


def _config_file() -> Path:
    return user_data_dir() / "config.json"


def _load_from(path: Path, config_type: type[Config]) -> Config | None:
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        known = {
            key: value
            for key, value in data.items()
            if key in config_type.__dataclass_fields__
        }
        return config_type(**known)
    except Exception as exc:
        LOGGER.warning("Failed to load config from %s: %s", path, exc)
        return None
