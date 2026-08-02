"""Background workers for folder scans, thumbnails, and metadata I/O."""

from __future__ import annotations

import os
import subprocess
import threading
from pathlib import Path

from PySide6.QtCore import QObject, QSize, Qt, QThread, Signal, Slot
from PySide6.QtGui import QImage, QImageReader

from mediaspectre.metadata import read_metadata, write_metadata
from mediaspectre.models import MediaItem, media_kind_for_path
from mediaspectre.video_tools import require_ffmpeg


class FolderScanWorker(QObject):
    batch_found = Signal(int, object)
    completed = Signal(int, int, str)

    def __init__(self) -> None:
        super().__init__()
        self._generation = 0
        self._generation_lock = threading.Lock()

    def set_generation(self, generation: int) -> None:
        """Cancel older scans without touching the worker's event loop."""
        with self._generation_lock:
            self._generation = generation

    def _is_current(self, generation: int) -> bool:
        with self._generation_lock:
            return generation == self._generation

    @Slot(str, bool, int)
    def scan(self, folder: str, recursive: bool, generation: int) -> None:
        if not self._is_current(generation):
            return
        root = Path(folder)
        items: list[MediaItem] = []
        error = ""

        try:
            walker = os.walk(root) if recursive else [(root, [], os.listdir(root))]
            for directory, _directories, filenames in walker:
                if QThread.currentThread().isInterruptionRequested() or not self._is_current(generation):
                    return
                directory_path = Path(directory)
                for filename in filenames:
                    path = directory_path / filename
                    kind = media_kind_for_path(path)
                    if kind is None or not path.is_file():
                        continue
                    try:
                        stat = path.stat()
                    except OSError:
                        continue
                    items.append(MediaItem(path, kind, stat.st_size, stat.st_mtime))

            items.sort(key=lambda item: (item.name.casefold(), str(item.path).casefold()))
            for offset in range(0, len(items), 64):
                if QThread.currentThread().isInterruptionRequested() or not self._is_current(generation):
                    return
                self.batch_found.emit(generation, items[offset : offset + 64])
        except OSError as exc:
            error = str(exc)

        self.completed.emit(generation, len(items), error)


class ThumbnailWorker(QObject):
    thumbnail_ready = Signal(int, str, object, str)

    def __init__(self) -> None:
        super().__init__()
        self._generation = 0
        self._generation_lock = threading.Lock()

    def set_generation(self, generation: int) -> None:
        """Make already queued requests from older scans cheap to discard."""
        with self._generation_lock:
            self._generation = generation

    def _is_current(self, generation: int) -> bool:
        with self._generation_lock:
            return generation == self._generation

    @Slot(str, object, int)
    def generate(self, path: str, requested_size: QSize, generation: int) -> None:
        if not self._is_current(generation):
            return
        media_path = Path(path)
        kind = media_kind_for_path(media_path)
        image = QImage()
        error = ""

        try:
            if kind is not None and kind.value == "image":
                image = self._image_thumbnail(media_path, requested_size)
            elif kind is not None and kind.value == "video":
                image = self._video_thumbnail(media_path, requested_size)
            if image.isNull():
                error = "No thumbnail could be decoded."
        except Exception as exc:  # Worker boundaries must report failures to the UI.
            error = str(exc)

        if self._is_current(generation):
            self.thumbnail_ready.emit(generation, str(media_path), image, error)

    @staticmethod
    def _image_thumbnail(path: Path, requested_size: QSize) -> QImage:
        reader = QImageReader(str(path))
        reader.setAutoTransform(True)
        source_size = reader.size()
        if source_size.isValid():
            source_size.scale(requested_size, Qt.AspectRatioMode.KeepAspectRatio)
            reader.setScaledSize(source_size)
        return reader.read()

    @staticmethod
    def _video_thumbnail(path: Path, requested_size: QSize) -> QImage:
        width = max(1, requested_size.width())
        height = max(1, requested_size.height())
        command = [
            require_ffmpeg(),
            "-hide_banner",
            "-loglevel",
            "error",
            "-ss",
            "1",
            "-i",
            str(path),
            "-frames:v",
            "1",
            "-vf",
            f"scale={width}:{height}:force_original_aspect_ratio=decrease",
            "-f",
            "image2pipe",
            "-vcodec",
            "png",
            "-",
        ]
        creation_flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        result = subprocess.run(
            command,
            capture_output=True,
            check=True,
            timeout=20,
            creationflags=creation_flags,
        )
        return QImage.fromData(result.stdout, "PNG")


class MetadataWorker(QObject):
    loaded = Signal(int, str, object, str)
    saved = Signal(int, str, str)

    def __init__(self) -> None:
        super().__init__()
        self._load_generation = 0
        self._generation_lock = threading.Lock()

    def set_load_generation(self, generation: int) -> None:
        with self._generation_lock:
            self._load_generation = generation

    def _is_current_load(self, generation: int) -> bool:
        with self._generation_lock:
            return generation == self._load_generation

    @Slot(str, int)
    def load(self, path: str, generation: int) -> None:
        if not self._is_current_load(generation):
            return
        try:
            snapshot = read_metadata(path)
            if self._is_current_load(generation):
                self.loaded.emit(generation, path, snapshot, "")
        except Exception as exc:  # MetaToolkit errors are displayed in the panel.
            if self._is_current_load(generation):
                self.loaded.emit(generation, path, None, str(exc))

    @Slot(str, str, object, int)
    def save(self, source: str, output: str, metadata: object, generation: int) -> None:
        try:
            result = write_metadata(source, output, dict(metadata))
            self.saved.emit(generation, str(result), "")
        except Exception as exc:
            self.saved.emit(generation, output, str(exc))
