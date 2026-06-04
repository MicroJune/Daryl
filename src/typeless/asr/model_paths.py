"""Bundled model discovery and validation."""

from __future__ import annotations

from pathlib import Path

from typeless.paths import bundled_model_dir

REQUIRED_MODEL_FILES = (
    "model.pt",
    "model.py",
    "config.yaml",
)


class ModelNotFoundError(RuntimeError):
    """Raised when the bundled speech model is incomplete or missing."""


def resolve_model_dir() -> Path:
    model_dir = bundled_model_dir()
    missing = [
        filename
        for filename in REQUIRED_MODEL_FILES
        if not (model_dir / filename).exists()
    ]
    if missing:
        joined = ", ".join(missing)
        raise ModelNotFoundError(
            f"Bundled speech model is missing files: {joined}. "
            f"Expected model directory: {model_dir}"
        )
    return model_dir
