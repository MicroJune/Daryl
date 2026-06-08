"""Top-level application bootstrap."""

import sys

from typeless.app_logging import configure_logging
from typeless.platform.windows import ensure_windows


def run() -> None:
    ensure_windows()
    configure_logging()

    from PyQt6.QtWidgets import QApplication

    from typeless.asr.engine import SenseVoiceEngine
    from typeless.ui import theme
    from typeless.ui.main_window import TypeLessApp

    app = QApplication(sys.argv)
    theme.apply(app)

    window = TypeLessApp(engine=SenseVoiceEngine())
    window.show()

    sys.exit(app.exec())
