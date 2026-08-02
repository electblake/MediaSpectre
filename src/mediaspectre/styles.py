"""Application stylesheet."""

APP_STYLE = """
QMainWindow, QWidget {
    background: #11151c;
    color: #e8edf5;
    font-family: "Segoe UI";
    font-size: 10pt;
}
QLabel#brand {
    color: #f7f9fc;
    font-size: 21pt;
    font-weight: 700;
}
QLabel#subtitle, QLabel#muted {
    color: #8d99aa;
}
QLabel#panelTitle {
    color: #7f8da3;
    font-size: 8pt;
    font-weight: 700;
    letter-spacing: 1px;
}
QLabel#fieldLabel {
    color: #b9c3d1;
    font-size: 9pt;
    font-weight: 600;
}
QLabel#propertyName {
    color: #f7f9fc;
    font-size: 14pt;
    font-weight: 650;
}
QLabel#countBadge {
    background: #182231;
    border: 1px solid #29384c;
    border-radius: 8px;
    color: #a9c3e8;
    padding: 10px;
}
QLabel#successBadge, QLabel#warningBadge {
    border-radius: 6px;
    font-size: 9pt;
    padding: 8px;
}
QLabel#successBadge {
    background: #153229;
    border: 1px solid #245944;
    color: #7ad7aa;
}
QLabel#warningBadge {
    background: #352a17;
    border: 1px solid #5d4921;
    color: #e5be6c;
}
QLabel#emptyState {
    color: #667489;
    font-size: 12pt;
}
QFrame#panel {
    background: #171c25;
    border: 1px solid #252d3a;
    border-radius: 12px;
}
QFrame#separator {
    color: #2a3341;
}
QLineEdit, QComboBox, QTableWidget {
    background: #11161e;
    border: 1px solid #303a49;
    border-radius: 7px;
    color: #e7ebf2;
    padding: 7px;
    selection-background-color: #2d6cdf;
}
QLineEdit:focus, QComboBox:focus, QTableWidget:focus {
    border-color: #4b83e6;
}
QComboBox::drop-down {
    border: none;
    width: 22px;
}
QPushButton, QToolButton {
    background: #242c38;
    border: 1px solid #354153;
    border-radius: 7px;
    color: #e3e8f0;
    min-height: 24px;
    padding: 6px 11px;
}
QPushButton:hover, QToolButton:hover {
    background: #303a49;
    border-color: #4b5a70;
}
QPushButton:disabled, QToolButton:disabled {
    color: #657083;
    background: #1c222c;
    border-color: #29313e;
}
QPushButton#primaryButton {
    background: #2f6fed;
    border-color: #3979ef;
    color: white;
    font-weight: 600;
}
QPushButton#primaryButton:hover {
    background: #3e7af0;
}
QListWidget#mediaGrid {
    background: transparent;
    border: none;
    outline: none;
}
QListWidget#mediaGrid::item {
    background: #1d2430;
    border: 1px solid #293342;
    border-radius: 9px;
    color: #dce3ed;
    padding: 8px;
}
QListWidget#mediaGrid::item:hover {
    background: #252f3d;
    border-color: #3d4c60;
}
QListWidget#mediaGrid::item:selected {
    background: #243b65;
    border: 2px solid #4d88f2;
}
QHeaderView::section {
    background: #202733;
    border: none;
    border-bottom: 1px solid #303a49;
    color: #8f9caf;
    font-weight: 600;
    padding: 7px;
}
QTableWidget {
    gridline-color: #252e3b;
    padding: 0;
}
QTableWidget::item {
    padding: 5px;
}
QTableWidget::item:selected {
    background: #263c62;
}
QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background: #394557;
    border-radius: 5px;
    min-height: 24px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}
QSplitter::handle {
    background: transparent;
    width: 10px;
}
QStatusBar {
    color: #8996a8;
}
QProgressBar {
    background: #1c222c;
    border: 1px solid #303a49;
    border-radius: 4px;
    height: 6px;
}
QProgressBar::chunk {
    background: #3f7df0;
    border-radius: 3px;
}
"""
