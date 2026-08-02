"""QApplication bootstrap."""

from __future__ import annotations

import sys

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QApplication

from mediaspectre.main_window import MainWindow


def create_application(argv: list[str] | None = None) -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication(argv if argv is not None else sys.argv)
    QCoreApplication.setOrganizationName("MediaSpectre")
    QCoreApplication.setApplicationName("MediaSpectre")
    QCoreApplication.setApplicationVersion("0.1.0")
    app.setStyle("Fusion")
    return app


def run() -> int:
    app = create_application()
    window = MainWindow()
    window.show()
    return app.exec()
