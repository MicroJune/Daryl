"""Persisted user configuration."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from pathlib import Path

from typeless.paths import project_root, user_data_dir


@dataclass
class Config:
    hotkey: str = "ctrl+shift+space"

    @classmethod
    def load(cls) -> "Config":
        for path in (_config_file(), _legacy_config_file()):
            config = _load_from(path, cls)
            if config is not None:
                return config
        return cls()

    def save(self) -> None:
        path = _config_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(asdict(self), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )


def _config_file() -> Path:
    return user_data_dir() / "config.json"


def _legacy_config_file() -> Path:
    return project_root() / "config.json"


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
    except Exception:
        return None
