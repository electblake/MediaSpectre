from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from mediaspectre.application import create_application
from mediaspectre.main_window import MainWindow
from mediaspectre.metadata import MetadataSnapshot


def test_main_window_starts_with_media_first_workspace() -> None:
    app = create_application(["mediaspectre-test"])
    window = MainWindow()

    assert window.splitter.count() == 2
    assert window.media_stack.currentWidget() is window.empty_label
    assert window.empty_label.text() == "Choose a folder to browse media."
    assert window.grid.iconSize().width() == 128
    assert window.remove_field_button.isEnabled() is False
    assert window.styleSheet() == ""
    assert app.styleSheet() == ""

    window._current_path = Path("sample.png")
    window._populate_properties(MetadataSnapshot({}, {}))
    assert window.properties.rowCount() == 1
    assert window.properties.item(0, 1).text() == "No embedded metadata found"

    window.close()
    app.processEvents()
