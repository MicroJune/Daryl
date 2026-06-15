"""Top-level application bootstrap."""

import ctypes
import logging
import os
import sys

from typeless.app_logging import configure_logging
from typeless.paths import bundle_root
from typeless.platform.windows import ensure_windows, set_app_user_model_id

LOGGER = logging.getLogger(__name__)
_SINGLE_INSTANCE_MUTEX_HANDLE: int | None = None
_ERROR_ALREADY_EXISTS = 183


def _acquire_single_instance() -> bool:
    """Return False when another TypeLess process is already running."""
    global _SINGLE_INSTANCE_MUTEX_HANDLE
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.CreateMutexW(None, False, "Local\\TypeLessSingleInstance")
    if not handle:
        LOGGER.warning("CreateMutexW failed: error %d", kernel32.GetLastError())
        return True
    _SINGLE_INSTANCE_MUTEX_HANDLE = handle
    if kernel32.GetLastError() == _ERROR_ALREADY_EXISTS:
        LOGGER.info("Another TypeLess instance is already running; exiting")
        return False
    return True


def run() -> None:
    ensure_windows()
    set_app_user_model_id()
    configure_logging()
    if not _acquire_single_instance():
        return

    from PyQt6.QtGui import QIcon
    from PyQt6.QtWidgets import QApplication

    from typeless.asr.engine import SenseVoiceEngine
    from typeless.ui import theme
    from typeless.ui.main_window import TypeLessApp

    app = QApplication(sys.argv)
    ico = bundle_root() / "src" / "img" / "typeless.ico"
    if ico.exists():
        app.setWindowIcon(QIcon(str(ico)))
    theme.apply(app)

    window = TypeLessApp(engine=SenseVoiceEngine())
    window.show()

    # sys.exit() can hang here because daemon threads (ASR, meeting pipeline)
    # keep the GIL active during cleanup. os._exit() terminates immediately;
    # daemon threads are killed by the OS along with the process.
    os._exit(app.exec())
