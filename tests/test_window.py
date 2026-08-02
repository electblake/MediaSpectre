from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from mediaspectre.application import create_application
from mediaspectre.main_window import MainWindow


def test_main_window_starts_with_three_panels() -> None:
    app = create_application(["mediaspectre-test"])
    window = MainWindow()

    assert window.splitter.count() == 3
    assert window.styleSheet() == ""
    assert app.styleSheet() == ""

    window.close()
    app.processEvents()
