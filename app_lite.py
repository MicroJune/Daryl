#!/usr/bin/env python3
"""Lite launcher: uses faster-whisper instead of FunASR/SenseVoice."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from typeless.app_logging import configure_logging
from typeless.platform.windows import ensure_windows


def main() -> None:
    ensure_windows()
    configure_logging()

    from typeless.asr.whisper_engine import WhisperEngine
    from typeless.ui.main_window import TypeLessApp

    TypeLessApp(engine=WhisperEngine()).mainloop()


if __name__ == "__main__":
    main()
