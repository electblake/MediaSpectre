from pathlib import Path

import pytest

from mediaspectre.models import MediaKind, media_kind_for_path


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        ("photo.JPG", MediaKind.IMAGE),
        ("graphic.png", MediaKind.IMAGE),
        ("clip.MOV", MediaKind.VIDEO),
        ("movie.mkv", MediaKind.VIDEO),
        ("notes.txt", None),
    ],
)
def test_media_kind_for_path(filename: str, expected: MediaKind | None) -> None:
    assert media_kind_for_path(Path(filename)) is expected
