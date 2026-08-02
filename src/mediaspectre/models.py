"""Small, Qt-independent data models used by the application."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path


class MediaKind(StrEnum):
    IMAGE = "image"
    VIDEO = "video"


IMAGE_EXTENSIONS = frozenset({".jpg", ".jpeg", ".png"})
VIDEO_EXTENSIONS = frozenset({".mp4", ".mov", ".mkv", ".avi"})
SUPPORTED_EXTENSIONS = IMAGE_EXTENSIONS | VIDEO_EXTENSIONS


@dataclass(frozen=True, slots=True)
class MediaItem:
    path: Path
    kind: MediaKind
    size: int
    modified_at: float

    @property
    def name(self) -> str:
        return self.path.name


def media_kind_for_path(path: str | Path) -> MediaKind | None:
    suffix = Path(path).suffix.lower()
    if suffix in IMAGE_EXTENSIONS:
        return MediaKind.IMAGE
    if suffix in VIDEO_EXTENSIONS:
        return MediaKind.VIDEO
    return None
