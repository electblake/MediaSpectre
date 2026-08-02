from pathlib import Path

from PIL import Image

from mediaspectre.metadata import (
    flatten_metadata,
    parse_metadata_value,
    read_metadata,
    write_metadata,
)
from mediaspectre.video_tools import _runtime_directories


def test_flatten_metadata_handles_nested_objects_and_lists() -> None:
    value = {
        "streams": [{"codec": "h264", "size": {"height": 1080, "width": 1920}}],
        "title": "Demo",
    }

    assert flatten_metadata(value) == [
        ("streams[0].codec", "h264"),
        ("streams[0].size.height", "1080"),
        ("streams[0].size.width", "1920"),
        ("title", "Demo"),
    ]


def test_parse_metadata_value_preserves_plain_text_and_parses_json() -> None:
    assert parse_metadata_value("A title") == "A title"
    assert parse_metadata_value('{"rating": 5}') == {"rating": 5}
    assert parse_metadata_value("true") is True
    assert parse_metadata_value("42") == "42"


def test_png_metadata_round_trip_uses_metatoolkit(tmp_path: Path) -> None:
    source = tmp_path / "source.png"
    output = tmp_path / "tagged.png"
    Image.new("RGB", (24, 16), "#2f6fed").save(source)

    result = write_metadata(source, output, {"title": "MediaSpectre test"})
    snapshot = read_metadata(result)

    assert result == output
    assert snapshot.editable["title"] == "MediaSpectre test"
    assert snapshot.technical["generator"] == "metatoolkit"


def test_mise_ffmpeg_runtime_includes_conda_dll_directory(tmp_path: Path) -> None:
    executable = tmp_path / "8.1.2" / ".mise-bins" / "ffmpeg.exe"
    library_bin = tmp_path / "8.1.2" / "Library" / "bin"
    executable.parent.mkdir(parents=True)
    library_bin.mkdir(parents=True)

    assert _runtime_directories(executable) == [
        library_bin,
        executable.parent,
        tmp_path / "8.1.2",
    ]
