"""Main MediaSpectre window and its three-panel layout."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QSettings, QSize, Qt, QThread, Signal, Slot
from PySide6.QtGui import QAction, QCloseEvent, QIcon, QImage, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSplitter,
    QStyle,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from mediaspectre.metadata import MetadataSnapshot, flatten_metadata, parse_metadata_value
from mediaspectre.models import MediaItem, MediaKind
from mediaspectre.styles import APP_STYLE
from mediaspectre.video_tools import configure_video_tools
from mediaspectre.workers import FolderScanWorker, MetadataWorker, ThumbnailWorker


PATH_ROLE = Qt.ItemDataRole.UserRole
KIND_ROLE = Qt.ItemDataRole.UserRole + 1
EDITABLE_KEY_ROLE = Qt.ItemDataRole.UserRole + 2


class MainWindow(QMainWindow):
    scan_requested = Signal(str, bool, int)
    thumbnail_requested = Signal(str, object, int)
    metadata_requested = Signal(str, int)
    metadata_save_requested = Signal(str, str, object, int)

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("MediaSpectre")
        self.setMinimumSize(1040, 680)
        self.resize(1420, 860)
        self.setStyleSheet(APP_STYLE)

        self._settings = QSettings()
        self._scan_generation = 0
        self._metadata_generation = 0
        self._save_generation = 0
        self._media_count = 0
        self._current_path: Path | None = None
        self._snapshot: MetadataSnapshot | None = None
        self._items_by_path: dict[str, QListWidgetItem] = {}

        self._build_ui()
        self._build_workers()
        self._build_actions()
        self._restore_state()

    def _build_ui(self) -> None:
        central = QWidget(self)
        root = QVBoxLayout(central)
        root.setContentsMargins(18, 16, 18, 14)
        root.setSpacing(12)

        header = QHBoxLayout()
        brand = QLabel("MediaSpectre")
        brand.setObjectName("brand")
        subtitle = QLabel("Inspect and edit embedded media metadata")
        subtitle.setObjectName("subtitle")
        header.addWidget(brand)
        header.addWidget(subtitle)
        header.addStretch(1)
        root.addLayout(header)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.addWidget(self._create_source_panel())
        self.splitter.addWidget(self._create_grid_panel())
        self.splitter.addWidget(self._create_properties_panel())
        self.splitter.setSizes([255, 790, 360])
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setStretchFactor(2, 0)
        root.addWidget(self.splitter, 1)

        self.setCentralWidget(central)

        self.progress = QProgressBar()
        self.progress.setFixedWidth(150)
        self.progress.setTextVisible(False)
        self.progress.hide()
        self.statusBar().addPermanentWidget(self.progress)
        self.statusBar().showMessage("Choose a folder to begin")

    def _create_source_panel(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("panel")
        panel.setMinimumWidth(220)
        panel.setMaximumWidth(330)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        title = QLabel("SOURCE")
        title.setObjectName("panelTitle")
        layout.addWidget(title)

        description = QLabel("Choose a computer folder containing images or videos.")
        description.setObjectName("muted")
        description.setWordWrap(True)
        layout.addWidget(description)

        path_label = QLabel("Folder path")
        path_label.setObjectName("fieldLabel")
        layout.addWidget(path_label)

        path_row = QHBoxLayout()
        self.path_edit = QLineEdit()
        self.path_edit.setPlaceholderText("C:\\Media")
        self.path_edit.returnPressed.connect(self.scan_folder)
        browse = QToolButton()
        browse.setText("…")
        browse.setToolTip("Choose folder")
        browse.clicked.connect(self.choose_folder)
        path_row.addWidget(self.path_edit, 1)
        path_row.addWidget(browse)
        layout.addLayout(path_row)

        self.recursive_check = QCheckBox("Include subfolders")
        self.recursive_check.setChecked(True)
        layout.addWidget(self.recursive_check)

        scan_button = QPushButton("Scan folder")
        scan_button.setObjectName("primaryButton")
        scan_button.clicked.connect(self.scan_folder)
        layout.addWidget(scan_button)

        separator = QFrame()
        separator.setFrameShape(QFrame.Shape.HLine)
        separator.setObjectName("separator")
        layout.addWidget(separator)

        formats_title = QLabel("SUPPORTED")
        formats_title.setObjectName("panelTitle")
        layout.addWidget(formats_title)
        formats = QLabel("Images  ·  JPG, JPEG, PNG\nVideos  ·  MP4, MOV, MKV, AVI")
        formats.setObjectName("muted")
        formats.setWordWrap(True)
        layout.addWidget(formats)

        video_tools = configure_video_tools()
        self.video_support = QLabel(video_tools.status_text)
        self.video_support.setObjectName("successBadge" if video_tools.ready else "warningBadge")
        self.video_support.setWordWrap(True)
        layout.addWidget(self.video_support)
        layout.addStretch(1)

        self.source_count = QLabel("No folder loaded")
        self.source_count.setObjectName("countBadge")
        self.source_count.setWordWrap(True)
        layout.addWidget(self.source_count)
        return panel

    def _create_grid_panel(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("panel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        heading = QHBoxLayout()
        title = QLabel("MEDIA")
        title.setObjectName("panelTitle")
        heading.addWidget(title)
        heading.addStretch(1)
        self.filter_combo = QComboBox()
        self.filter_combo.addItems(["All media", "Images", "Videos"])
        self.filter_combo.currentIndexChanged.connect(self._apply_filter)
        heading.addWidget(self.filter_combo)
        layout.addLayout(heading)

        self.empty_label = QLabel("Select a folder to populate the media grid")
        self.empty_label.setObjectName("emptyState")
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.grid = QListWidget()
        self.grid.setObjectName("mediaGrid")
        self.grid.setViewMode(QListWidget.ViewMode.IconMode)
        self.grid.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.grid.setMovement(QListWidget.Movement.Static)
        self.grid.setWrapping(True)
        self.grid.setWordWrap(True)
        self.grid.setUniformItemSizes(True)
        self.grid.setIconSize(QSize(190, 112))
        self.grid.setGridSize(QSize(216, 164))
        self.grid.setSpacing(8)
        self.grid.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.grid.currentItemChanged.connect(self._media_selected)

        layout.addWidget(self.empty_label, 1)
        layout.addWidget(self.grid, 1)
        self.grid.hide()
        return panel

    def _create_properties_panel(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("panel")
        panel.setMinimumWidth(310)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        title = QLabel("PROPERTIES")
        title.setObjectName("panelTitle")
        layout.addWidget(title)

        self.property_name = QLabel("Nothing selected")
        self.property_name.setObjectName("propertyName")
        self.property_name.setWordWrap(True)
        layout.addWidget(self.property_name)

        self.property_hint = QLabel("Select one media item to read its metadata.")
        self.property_hint.setObjectName("muted")
        self.property_hint.setWordWrap(True)
        layout.addWidget(self.property_hint)

        self.properties = QTableWidget(0, 2)
        self.properties.setHorizontalHeaderLabels(["Property", "Value"])
        self.properties.horizontalHeader().setStretchLastSection(True)
        self.properties.horizontalHeader().resizeSection(0, 138)
        self.properties.verticalHeader().hide()
        self.properties.setAlternatingRowColors(True)
        self.properties.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.properties.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.properties.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked
            | QAbstractItemView.EditTrigger.EditKeyPressed
        )
        self.properties.setWordWrap(True)
        layout.addWidget(self.properties, 1)

        edit_row = QHBoxLayout()
        self.add_field_button = QPushButton("Add field")
        self.add_field_button.clicked.connect(self._add_metadata_field)
        self.remove_field_button = QPushButton("Remove")
        self.remove_field_button.clicked.connect(self._remove_metadata_field)
        edit_row.addWidget(self.add_field_button)
        edit_row.addWidget(self.remove_field_button)
        layout.addLayout(edit_row)

        self.save_button = QPushButton("Save metadata as…")
        self.save_button.setObjectName("primaryButton")
        self.save_button.clicked.connect(self._save_metadata)
        layout.addWidget(self.save_button)
        self._set_metadata_controls_enabled(False)
        return panel

    def _build_workers(self) -> None:
        self._scan_thread = QThread(self)
        self._scan_thread.setObjectName("media-grid-items")
        self._scan_worker = FolderScanWorker()
        self._scan_worker.moveToThread(self._scan_thread)
        self.scan_requested.connect(self._scan_worker.scan)
        self._scan_worker.batch_found.connect(self._add_media_batch)
        self._scan_worker.completed.connect(self._scan_completed)
        self._scan_thread.start()

        self._thumbnail_thread = QThread(self)
        self._thumbnail_thread.setObjectName("media-grid-thumbnails")
        self._thumbnail_worker = ThumbnailWorker()
        self._thumbnail_worker.moveToThread(self._thumbnail_thread)
        self.thumbnail_requested.connect(self._thumbnail_worker.generate)
        self._thumbnail_worker.thumbnail_ready.connect(self._thumbnail_ready)
        self._thumbnail_thread.start()

        self._metadata_thread = QThread(self)
        self._metadata_thread.setObjectName("metadata-io")
        self._metadata_worker = MetadataWorker()
        self._metadata_worker.moveToThread(self._metadata_thread)
        self.metadata_requested.connect(self._metadata_worker.load)
        self.metadata_save_requested.connect(self._metadata_worker.save)
        self._metadata_worker.loaded.connect(self._metadata_loaded)
        self._metadata_worker.saved.connect(self._metadata_saved)
        self._metadata_thread.start()

    def _build_actions(self) -> None:
        open_action = QAction("Open folder…", self)
        open_action.setShortcut("Ctrl+O")
        open_action.triggered.connect(self.choose_folder)
        self.addAction(open_action)

        refresh_action = QAction("Refresh", self)
        refresh_action.setShortcut("F5")
        refresh_action.triggered.connect(self.scan_folder)
        self.addAction(refresh_action)

    def _restore_state(self) -> None:
        geometry = self._settings.value("window/geometry")
        if geometry:
            self.restoreGeometry(geometry)
        splitter_state = self._settings.value("window/splitter")
        if splitter_state:
            self.splitter.restoreState(splitter_state)
        last_folder = self._settings.value("source/folder", "", str)
        if last_folder and Path(last_folder).is_dir():
            self.path_edit.setText(last_folder)

    @Slot()
    def choose_folder(self) -> None:
        initial = self.path_edit.text().strip() or str(Path.home())
        folder = QFileDialog.getExistingDirectory(self, "Choose media folder", initial)
        if folder:
            self.path_edit.setText(folder)
            self.scan_folder()

    @Slot()
    def scan_folder(self) -> None:
        folder_text = self.path_edit.text().strip().strip('"')
        folder = Path(folder_text).expanduser()
        if not folder.is_dir():
            QMessageBox.warning(self, "Folder not found", "Choose an existing folder to scan.")
            return

        self._settings.setValue("source/folder", str(folder))
        self._scan_generation += 1
        self._metadata_generation += 1
        self._scan_worker.set_generation(self._scan_generation)
        self._thumbnail_worker.set_generation(self._scan_generation)
        self._metadata_worker.set_load_generation(self._metadata_generation)
        self._media_count = 0
        self._current_path = None
        self._snapshot = None
        self._items_by_path.clear()
        self.grid.clear()
        self.grid.hide()
        self.empty_label.setText("Scanning folder…")
        self.empty_label.show()
        self.source_count.setText("Scanning…")
        self.property_name.setText("Nothing selected")
        self.property_hint.setText("Select one media item to read its metadata.")
        self.properties.setRowCount(0)
        self._set_metadata_controls_enabled(False)
        self.progress.setRange(0, 0)
        self.progress.show()
        self.statusBar().showMessage(f"Scanning {folder}")
        self.scan_requested.emit(str(folder), self.recursive_check.isChecked(), self._scan_generation)

    @Slot(int, object)
    def _add_media_batch(self, generation: int, batch: object) -> None:
        if generation != self._scan_generation:
            return
        placeholder = self.style().standardIcon(QStyle.StandardPixmap.SP_FileIcon)
        for media in batch:
            if not isinstance(media, MediaItem):
                continue
            item = QListWidgetItem(placeholder, media.name)
            item.setData(PATH_ROLE, str(media.path))
            item.setData(KIND_ROLE, media.kind.value)
            item.setToolTip(str(media.path))
            item.setTextAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
            item.setSizeHint(self.grid.gridSize())
            self.grid.addItem(item)
            self._items_by_path[str(media.path)] = item
            self.thumbnail_requested.emit(str(media.path), self.grid.iconSize(), generation)
            self._media_count += 1

        if self._media_count:
            self.empty_label.hide()
            self.grid.show()
        self._apply_filter()

    @Slot(int, int, str)
    def _scan_completed(self, generation: int, count: int, error: str) -> None:
        if generation != self._scan_generation:
            return
        self.progress.hide()
        if error:
            self.empty_label.setText("The folder could not be scanned")
            self.empty_label.show()
            self.statusBar().showMessage(f"Scan failed: {error}", 8000)
            self.source_count.setText("Scan failed")
            return
        noun = "item" if count == 1 else "items"
        self.source_count.setText(f"{count:,} media {noun}")
        self.statusBar().showMessage(f"Found {count:,} media {noun}", 5000)
        if not count:
            self.empty_label.setText("No supported media found in this folder")
            self.empty_label.show()

    @Slot(int, str, object, str)
    def _thumbnail_ready(self, generation: int, path: str, image: object, error: str) -> None:
        if generation != self._scan_generation:
            return
        item = self._items_by_path.get(path)
        if item is None or not isinstance(image, QImage):
            return
        if not image.isNull():
            item.setIcon(QIcon(QPixmap.fromImage(image)))
        elif error:
            item.setToolTip(f"{path}\nThumbnail: {error}")

    @Slot(QListWidgetItem, QListWidgetItem)
    def _media_selected(
        self,
        current: QListWidgetItem | None,
        _previous: QListWidgetItem | None,
    ) -> None:
        if current is None:
            return
        path = Path(current.data(PATH_ROLE))
        self._current_path = path
        self._snapshot = None
        self._metadata_generation += 1
        self._metadata_worker.set_load_generation(self._metadata_generation)
        self.property_name.setText(path.name)
        self.property_hint.setText("Reading metadata with MetaToolkit…")
        self.properties.setRowCount(0)
        self._set_metadata_controls_enabled(False)
        self.metadata_requested.emit(str(path), self._metadata_generation)

    @Slot(int, str, object, str)
    def _metadata_loaded(
        self,
        generation: int,
        path: str,
        snapshot: object,
        error: str,
    ) -> None:
        if generation != self._metadata_generation or self._current_path != Path(path):
            return
        if error or not isinstance(snapshot, MetadataSnapshot):
            self.property_hint.setText("Metadata could not be read")
            self._populate_error(error or "Unknown metadata error")
            self._set_metadata_controls_enabled(False)
            return

        self._snapshot = snapshot
        self.property_hint.setText("Double-click editable values to change them.")
        self._populate_properties(snapshot)
        self._set_metadata_controls_enabled(True)

    def _populate_properties(self, snapshot: MetadataSnapshot) -> None:
        self.properties.setSortingEnabled(False)
        self.properties.setRowCount(0)
        path = self._current_path
        if path is None:
            return

        try:
            stat = path.stat()
            file_rows = [
                ("Path", str(path)),
                ("Type", path.suffix.lstrip(".").upper()),
                ("Size", self._human_size(stat.st_size)),
                ("Modified", datetime.fromtimestamp(stat.st_mtime).astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")),
            ]
        except OSError:
            file_rows = [("Path", str(path)), ("Type", path.suffix.lstrip(".").upper())]

        self._append_section("File")
        for key, value in file_rows:
            self._append_property(key, value)

        self._append_section("Editable metadata")
        if snapshot.editable:
            for key in sorted(snapshot.editable, key=str.casefold):
                value = snapshot.editable[key]
                rendered = json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else str(value)
                self._append_property(str(key), rendered, editable_key=str(key))
        else:
            self._append_property("Status", "No editable metadata found")

        self._append_section("Technical metadata")
        technical_rows = flatten_metadata(snapshot.technical)
        if technical_rows:
            for key, value in technical_rows:
                self._append_property(key, value)
        else:
            self._append_property("Status", "No technical metadata found")

        self.properties.resizeRowsToContents()

    def _populate_error(self, error: str) -> None:
        self.properties.setRowCount(0)
        self._append_section("Metadata error")
        self._append_property("Details", error)
        self.properties.resizeRowsToContents()

    def _append_section(self, title: str) -> None:
        row = self.properties.rowCount()
        self.properties.insertRow(row)
        item = QTableWidgetItem(title.upper())
        item.setFlags(Qt.ItemFlag.ItemIsEnabled)
        item.setData(Qt.ItemDataRole.UserRole, "section")
        self.properties.setItem(row, 0, item)
        self.properties.setSpan(row, 0, 1, 2)

    def _append_property(self, key: str, value: str, editable_key: str | None = None) -> None:
        row = self.properties.rowCount()
        self.properties.insertRow(row)
        key_item = QTableWidgetItem(key)
        value_item = QTableWidgetItem(value)
        key_item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
        if editable_key is None:
            value_item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
        else:
            value_item.setData(EDITABLE_KEY_ROLE, editable_key)
            value_item.setToolTip("Double-click to edit")
        self.properties.setItem(row, 0, key_item)
        self.properties.setItem(row, 1, value_item)

    @Slot()
    def _add_metadata_field(self) -> None:
        if self._snapshot is None:
            return
        key, accepted = QInputDialog.getText(self, "Add metadata field", "Field name")
        key = key.strip()
        if not accepted or not key:
            return
        if any(key.casefold() == existing.casefold() for existing in self._collect_edits()):
            QMessageBox.information(self, "Field exists", "Edit the existing field in the table.")
            return
        value, accepted = QInputDialog.getMultiLineText(self, "Add metadata field", "Value")
        if not accepted:
            return
        editable = self._collect_edits()
        editable[key] = parse_metadata_value(value)
        self._snapshot = MetadataSnapshot(editable, self._snapshot.technical)
        self._populate_properties(self._snapshot)

    @Slot()
    def _remove_metadata_field(self) -> None:
        selected = self.properties.currentItem()
        if selected is None:
            return
        value_item = self.properties.item(selected.row(), 1)
        if value_item is None or value_item.data(EDITABLE_KEY_ROLE) is None:
            QMessageBox.information(self, "Select a field", "Select an editable metadata row first.")
            return
        editable = self._collect_edits()
        editable.pop(str(value_item.data(EDITABLE_KEY_ROLE)), None)
        if self._snapshot is not None:
            self._snapshot = MetadataSnapshot(editable, self._snapshot.technical)
            self._populate_properties(self._snapshot)

    def _collect_edits(self) -> dict[str, object]:
        values: dict[str, object] = {}
        for row in range(self.properties.rowCount()):
            item = self.properties.item(row, 1)
            if item is None:
                continue
            key = item.data(EDITABLE_KEY_ROLE)
            if key is not None:
                values[str(key)] = parse_metadata_value(item.text())
        return values

    @Slot()
    def _save_metadata(self) -> None:
        if self._current_path is None or self._snapshot is None:
            return
        source = self._current_path
        suggested = source.with_name(f"{source.stem}_metadata{source.suffix}")
        output, _selected_filter = QFileDialog.getSaveFileName(
            self,
            "Save metadata copy",
            str(suggested),
            f"{source.suffix.upper().lstrip('.')} file (*{source.suffix})",
        )
        if not output:
            return
        output_path = Path(output)
        if output_path.resolve() == source.resolve():
            QMessageBox.warning(
                self,
                "Choose a new file",
                "MetaToolkit writes a new media file. Choose a path different from the source.",
            )
            return

        self._save_generation += 1
        self.save_button.setEnabled(False)
        self.save_button.setText("Saving…")
        self.statusBar().showMessage("Writing metadata with MetaToolkit…")
        self.metadata_save_requested.emit(
            str(source),
            str(output_path),
            self._collect_edits(),
            self._save_generation,
        )

    @Slot(int, str, str)
    def _metadata_saved(self, generation: int, output: str, error: str) -> None:
        if generation != self._save_generation:
            return
        self.save_button.setText("Save metadata as…")
        self.save_button.setEnabled(self._snapshot is not None)
        if error:
            self.statusBar().showMessage("Metadata write failed", 8000)
            QMessageBox.critical(self, "Could not save metadata", error)
            return
        self.statusBar().showMessage(f"Saved metadata copy: {output}", 8000)
        QMessageBox.information(self, "Metadata saved", f"Created:\n{output}")
        if Path(output).parent == self._current_path.parent:
            self.scan_folder()

    @Slot()
    def _apply_filter(self) -> None:
        selected = self.filter_combo.currentText()
        visible = 0
        for index in range(self.grid.count()):
            item = self.grid.item(index)
            kind = item.data(KIND_ROLE)
            hidden = (selected == "Images" and kind != MediaKind.IMAGE.value) or (
                selected == "Videos" and kind != MediaKind.VIDEO.value
            )
            item.setHidden(hidden)
            visible += not hidden
        if self._media_count and not visible:
            self.empty_label.setText(f"No {selected.lower()} found")
            self.empty_label.show()
            self.grid.hide()
        elif self._media_count:
            self.empty_label.hide()
            self.grid.show()

    def _set_metadata_controls_enabled(self, enabled: bool) -> None:
        self.add_field_button.setEnabled(enabled)
        self.remove_field_button.setEnabled(enabled)
        self.save_button.setEnabled(enabled)

    @staticmethod
    def _human_size(size: int) -> str:
        value = float(size)
        for unit in ("B", "KB", "MB", "GB", "TB"):
            if value < 1024 or unit == "TB":
                return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
            value /= 1024
        return f"{size} B"

    def closeEvent(self, event: QCloseEvent) -> None:
        self._settings.setValue("window/geometry", self.saveGeometry())
        self._settings.setValue("window/splitter", self.splitter.saveState())
        for thread in (self._scan_thread, self._thumbnail_thread, self._metadata_thread):
            thread.requestInterruption()
            thread.quit()
        for thread in (self._scan_thread, self._thumbnail_thread, self._metadata_thread):
            thread.wait(3000)
        super().closeEvent(event)
