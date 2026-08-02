"""MetaToolkit-only adapter for embedded metadata operations."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

import metatoolkit

from mediaspectre.models import MediaKind, media_kind_for_path
from mediaspectre.video_tools import require_ffmpeg, require_ffprobe


@dataclass(frozen=True, slots=True)
class MetadataSnapshot:
    """Metadata formatted for both inspection and editing."""

    editable: dict[str, Any]
    technical: dict[str, Any]


def read_metadata(path: str | Path) -> MetadataSnapshot:
    """Read all embedded metadata through MetaToolkit."""
    media_path = Path(path)
    kind = media_kind_for_path(media_path)

    if kind is MediaKind.IMAGE:
        editable = metatoolkit.read_image_metadata(str(media_path)) or {}
        technical = metatoolkit.get_all_image_metadata(str(media_path)) or {}
    elif kind is MediaKind.VIDEO:
        require_ffprobe()
        editable = metatoolkit.read_video_metadata(str(media_path)) or {}
        technical = metatoolkit.get_all_video_metadata(str(media_path)) or {}
    else:
        raise ValueError(f"Unsupported media type: {media_path.suffix or '(none)'}")

    return MetadataSnapshot(dict(editable), dict(technical))


def write_metadata(
    source: str | Path,
    output: str | Path,
    metadata: Mapping[str, Any],
) -> Path:
    """Write embedded metadata through MetaToolkit to a separate output file."""
    source_path = Path(source)
    output_path = Path(output)
    kind = media_kind_for_path(source_path)

    if output_path.suffix.lower() != source_path.suffix.lower():
        raise ValueError("The output file must use the same extension as the source.")

    values = dict(metadata)
    if kind is MediaKind.IMAGE:
        result = metatoolkit.add_image_metadata(
            str(source_path),
            custom_metadata=values,
            output_path=str(output_path),
        )
    elif kind is MediaKind.VIDEO:
        require_ffmpeg()
        result = metatoolkit.add_video_metadata(
            str(source_path),
            output_path=str(output_path),
            custom_metadata=values,
        )
    else:
        raise ValueError(f"Unsupported media type: {source_path.suffix or '(none)'}")

    return Path(result)


def flatten_metadata(value: Any, prefix: str = "") -> list[tuple[str, str]]:
    """Flatten nested metadata into stable key/value rows for the properties table."""
    rows: list[tuple[str, str]] = []
    if isinstance(value, Mapping):
        for key in sorted(value, key=lambda item: str(item).casefold()):
            child_prefix = f"{prefix}.{key}" if prefix else str(key)
            rows.extend(flatten_metadata(value[key], child_prefix))
    elif isinstance(value, (list, tuple)):
        for index, child in enumerate(value):
            child_prefix = f"{prefix}[{index}]" if prefix else f"[{index}]"
            rows.extend(flatten_metadata(child, child_prefix))
    else:
        if isinstance(value, bytes):
            rendered = value.hex(" ")
        elif value is None:
            rendered = ""
        else:
            rendered = str(value)
        rows.append((prefix or "value", rendered))
    return rows


def parse_metadata_value(value: str) -> Any:
    """Preserve JSON-shaped values while leaving ordinary text untouched."""
    stripped = value.strip()
    if not stripped:
        return ""
    if stripped[0] not in "[{\"" and stripped not in {"true", "false", "null"}:
        return value
    try:
        return json.loads(stripped)
    except (json.JSONDecodeError, TypeError):
        return value
