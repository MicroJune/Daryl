"""Top-level application bootstrap."""

from typeless.app_logging import configure_logging
from typeless.platform.windows import ensure_windows


def run() -> None:
    ensure_windows()
    configure_logging()

    from typeless.asr.engine import SenseVoiceEngine
    from typeless.ui.main_window import TypeLessApp

    TypeLessApp(engine=SenseVoiceEngine()).mainloop()
