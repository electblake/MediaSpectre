"""Main MediaSpectre window and its media-first desktop layout."""

from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QLocale, QSize, Qt, QThread, Signal, Slot
from PySide6.QtGui import QAction, QCloseEvent, QIcon, QImage, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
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
    QStackedWidget,
    QStyle,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from mediaspectre.metadata import (
    MetadataSnapshot,
    flatten_metadata,
    parse_metadata_value,
)
from mediaspectre.models import MediaItem
from mediaspectre.workers import FolderScanWorker, MetadataWorker, ThumbnailWorker

PATH_ROLE = Qt.ItemDataRole.UserRole
EDITABLE_KEY_ROLE = Qt.ItemDataRole.UserRole + 2


class MainWindow(QMainWindow):
    scan_requested = Signal(str, bool, int)
    thumbnail_requested = Signal(str, object, int)
    metadata_requested = Signal(str, int)
    metadata_save_requested = Signal(str, str, object, int)

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("MediaSpectre")
        self.setMinimumSize(720, 480)
        self.resize(1200, 760)

        self._scan_generation = 0
        self._metadata_generation = 0
        self._save_generation = 0
        self._media_count = 0
        self._current_path: Path | None = None
        self._snapshot: MetadataSnapshot | None = None
        self._items_by_path: dict[str, QListWidgetItem] = {}

        self._build_ui()
        self._build_actions()
        self._build_workers()

    def _build_ui(self) -> None:
        central = QWidget(self)
        root = QVBoxLayout(central)

        folder_row = QHBoxLayout()
        folder_label = QLabel("&Folder:")
        self.path_edit = QLineEdit()
        self.path_edit.setAccessibleName("Folder")
        self.path_edit.setPlaceholderText("Choose a folder or enter a path")
        self.path_edit.setClearButtonEnabled(True)
        self.path_edit.returnPressed.connect(self.scan_folder)
        folder_label.setBuddy(self.path_edit)

        self.browse_button = QPushButton("&Browse…")
        self.browse_button.setToolTip("Choose a media folder (Ctrl+O)")
        self.browse_button.clicked.connect(self.choose_folder)

        folder_row.addWidget(folder_label)
        folder_row.addWidget(self.path_edit, 1)
        folder_row.addWidget(self.browse_button)
        root.addLayout(folder_row)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.addWidget(self._create_grid_panel())
        self.splitter.addWidget(self._create_properties_panel())
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 0)
        self.splitter.setSizes([760, 420])
        root.addWidget(self.splitter, 1)

        self.setCentralWidget(central)

        self.scan_progress = QProgressBar()
        self.scan_progress.setAccessibleName("Folder scan progress")
        self.scan_progress.setFixedWidth(140)
        self.scan_progress.setTextVisible(False)
        self.scan_progress.hide()
        self.statusBar().addPermanentWidget(self.scan_progress)
        self.statusBar().showMessage("Choose a folder to begin")

    def _create_grid_panel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 6, 0)

        layout.addWidget(QLabel("Media"))

        self.media_stack = QStackedWidget()
        self.empty_label = QLabel("Choose a folder to browse media.")
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_label.setWordWrap(True)
        self.media_stack.addWidget(self.empty_label)

        self.grid = QListWidget()
        self.grid.setAccessibleName("Media")
        self.grid.setViewMode(QListWidget.ViewMode.IconMode)
        self.grid.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.grid.setMovement(QListWidget.Movement.Static)
        self.grid.setIconSize(QSize(128, 96))
        self.grid.setGridSize(QSize(164, 132))
        self.grid.setWordWrap(True)
        self.grid.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.grid.currentItemChanged.connect(self._media_selected)
        self.media_stack.addWidget(self.grid)

        layout.addWidget(self.media_stack, 1)
        return panel

    def _create_properties_panel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(6, 0, 0, 0)

        layout.addWidget(QLabel("Properties"))

        self.property_name = QLabel("No media selected")
        self.property_name.setWordWrap(True)
        layout.addWidget(self.property_name)

        self.properties = QTableWidget(0, 2)
        self.properties.setAccessibleName("Metadata properties")
        self.properties.setHorizontalHeaderLabels(["Property", "Value"])
        self.properties.horizontalHeader().setStretchLastSection(True)
        self.properties.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        self.properties.horizontalHeader().resizeSection(0, 180)
        self.properties.verticalHeader().hide()
        self.properties.setAlternatingRowColors(True)
        self.properties.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.properties.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.properties.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked
            | QAbstractItemView.EditTrigger.EditKeyPressed
        )
        self.properties.currentCellChanged.connect(self._update_remove_button)
        layout.addWidget(self.properties, 1)

        edit_row = QHBoxLayout()
        self.add_field_button = QPushButton("Add field")
        self.add_field_button.clicked.connect(self._add_metadata_field)
        self.remove_field_button = QPushButton("Remove field")
        self.remove_field_button.clicked.connect(self._remove_metadata_field)
        edit_row.addWidget(self.add_field_button)
        edit_row.addWidget(self.remove_field_button)
        layout.addLayout(edit_row)

        self.save_button = QPushButton("Save metadata as…")
        self.save_button.clicked.connect(self._save_metadata)
        layout.addWidget(self.save_button)
        self._set_metadata_controls_enabled(False)

        self.setTabOrder(self.path_edit, self.browse_button)
        self.setTabOrder(self.browse_button, self.grid)
        self.setTabOrder(self.grid, self.properties)
        self.setTabOrder(self.properties, self.add_field_button)
        self.setTabOrder(self.add_field_button, self.remove_field_button)
        self.setTabOrder(self.remove_field_button, self.save_button)
        return panel

    def _build_workers(self) -> None:
        self._scan_thread = QThread(self)
        self._scan_worker = FolderScanWorker()
        self._scan_worker.moveToThread(self._scan_thread)
        self.scan_requested.connect(self._scan_worker.scan)
        self._scan_worker.batch_found.connect(self._add_media_batch)
        self._scan_worker.completed.connect(self._scan_completed)
        self._scan_thread.start()

        self._thumbnail_thread = QThread(self)
        self._thumbnail_worker = ThumbnailWorker()
        self._thumbnail_worker.moveToThread(self._thumbnail_thread)
        self.thumbnail_requested.connect(self._thumbnail_worker.generate)
        self._thumbnail_worker.thumbnail_ready.connect(self._thumbnail_ready)
        self._thumbnail_thread.start()

        self._metadata_thread = QThread(self)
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
        self.empty_label.setText("Scanning folder…")
        self.media_stack.setCurrentWidget(self.empty_label)
        self.property_name.setText("No media selected")
        self.properties.setRowCount(0)
        self._set_metadata_controls_enabled(False)
        self.scan_progress.setRange(0, 0)
        self.scan_progress.show()
        self.statusBar().showMessage(f"Scanning {folder}")
        self.scan_requested.emit(str(folder), False, self._scan_generation)

    @Slot(int, object)
    def _add_media_batch(self, generation: int, batch: object) -> None:
        if generation != self._scan_generation:
            return
        placeholder = self.style().standardIcon(QStyle.StandardPixmap.SP_FileIcon)
        thumbnail_size = self.grid.iconSize()
        for media in batch:
            if not isinstance(media, MediaItem):
                continue
            item = QListWidgetItem(placeholder, media.name)
            item.setData(PATH_ROLE, str(media.path))
            item.setToolTip(str(media.path))
            self.grid.addItem(item)
            self._items_by_path[str(media.path)] = item
            self.thumbnail_requested.emit(str(media.path), thumbnail_size, generation)
            self._media_count += 1

        if self._media_count:
            self.media_stack.setCurrentWidget(self.grid)

    @Slot(int, int, str)
    def _scan_completed(self, generation: int, count: int, error: str) -> None:
        if generation != self._scan_generation:
            return
        self.scan_progress.hide()
        if error:
            self.empty_label.setText("This folder could not be scanned.")
            self.media_stack.setCurrentWidget(self.empty_label)
            self.statusBar().showMessage(f"Scan failed: {error}", 8000)
            return
        if not count:
            self.empty_label.setText("No supported media found in this folder.")
            self.media_stack.setCurrentWidget(self.empty_label)
        noun = "item" if count == 1 else "items"
        count_text = QLocale().toString(count)
        self.statusBar().showMessage(f"Found {count_text} media {noun}", 5000)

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
        self.properties.setRowCount(0)
        self._set_metadata_controls_enabled(False)
        self.statusBar().showMessage("Reading metadata with MetaToolkit…")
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
            self.statusBar().showMessage("Metadata could not be read", 8000)
            self._populate_error(error or "Unknown metadata error")
            self._set_metadata_controls_enabled(False)
            return

        self._snapshot = snapshot
        self._populate_properties(snapshot)
        self._set_metadata_controls_enabled(True)
        self.statusBar().showMessage("Metadata loaded", 3000)

    def _populate_properties(self, snapshot: MetadataSnapshot) -> None:
        self.properties.setRowCount(0)
        path = self._current_path
        if path is None:
            return

        if snapshot.editable:
            for key in sorted(snapshot.editable, key=str.casefold):
                value = snapshot.editable[key]
                rendered = json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else str(value)
                self._append_property(f"Metadata.{key}", rendered, editable_key=str(key))

        technical_rows = flatten_metadata(snapshot.technical)
        for key, value in technical_rows:
            self._append_property(f"Technical.{key}", value)

        if not snapshot.editable and not technical_rows:
            self._append_property("Metadata", "No embedded metadata found")

    def _populate_error(self, error: str) -> None:
        self.properties.setRowCount(0)
        self._append_property("Error", error)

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

    def _set_metadata_controls_enabled(self, enabled: bool) -> None:
        self.add_field_button.setEnabled(enabled)
        self.save_button.setEnabled(enabled)
        self._update_remove_button()

    @Slot(int, int, int, int)
    def _update_remove_button(
        self,
        _current_row: int = -1,
        _current_column: int = -1,
        _previous_row: int = -1,
        _previous_column: int = -1,
    ) -> None:
        selected = self.properties.currentItem()
        editable = False
        if self._snapshot is not None and selected is not None:
            value_item = self.properties.item(selected.row(), 1)
            editable = value_item is not None and value_item.data(EDITABLE_KEY_ROLE) is not None
        self.remove_field_button.setEnabled(editable)

    def closeEvent(self, event: QCloseEvent) -> None:
        for thread in (self._scan_thread, self._thumbnail_thread, self._metadata_thread):
            thread.requestInterruption()
            thread.quit()
        for thread in (self._scan_thread, self._thumbnail_thread, self._metadata_thread):
            thread.wait(3000)
        super().closeEvent(event)
