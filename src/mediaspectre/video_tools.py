"""Discover and prepare FFmpeg tools for ordinary and windowed launches."""

from __future__ import annotations

import os
import shutil
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class VideoTools:
    ffmpeg: Path | None
    ffprobe: Path | None
    ffmpeg_error: str = ""
    ffprobe_error: str = ""

    @property
    def ffmpeg_ready(self) -> bool:
        return self.ffmpeg is not None and not self.ffmpeg_error

    @property
    def ffprobe_ready(self) -> bool:
        return self.ffprobe is not None and not self.ffprobe_error

    @property
    def ready(self) -> bool:
        return self.ffmpeg_ready and self.ffprobe_ready

    @property
    def status_text(self) -> str:
        if self.ready:
            return "Video tools ready"
        problems: list[str] = []
        if not self.ffmpeg_ready:
            problems.append("FFmpeg " + (self.ffmpeg_error or "not found"))
        if not self.ffprobe_ready:
            problems.append("FFprobe " + (self.ffprobe_error or "not found"))
        return "; ".join(problems)


_cache_lock = threading.Lock()
_cached_tools: VideoTools | None = None


def configure_video_tools(*, force: bool = False) -> VideoTools:
    """Resolve both commands, add required DLL directories, and verify execution."""
    global _cached_tools
    with _cache_lock:
        if _cached_tools is not None and not force:
            return _cached_tools

        ffmpeg = _find_tool("ffmpeg")
        ffprobe = _find_tool("ffprobe")
        runtime_directories: list[Path] = []
        for executable in (ffmpeg, ffprobe):
            if executable is not None:
                runtime_directories.extend(_runtime_directories(executable))
        _prepend_process_path(runtime_directories)

        # Re-resolve after expanding PATH so a sibling command can become visible.
        ffmpeg = ffmpeg or _find_tool("ffmpeg")
        ffprobe = ffprobe or _find_tool("ffprobe")
        ffmpeg_error = _validate_tool(ffmpeg)
        ffprobe_error = _validate_tool(ffprobe)
        _cached_tools = VideoTools(ffmpeg, ffprobe, ffmpeg_error, ffprobe_error)
        return _cached_tools


def require_ffmpeg() -> str:
    tools = configure_video_tools()
    if not tools.ffmpeg_ready:
        raise RuntimeError(f"FFmpeg is unavailable: {tools.ffmpeg_error or 'executable not found'}")
    return str(tools.ffmpeg)


def require_ffprobe() -> str:
    tools = configure_video_tools()
    if not tools.ffprobe_ready:
        raise RuntimeError(f"FFprobe is unavailable: {tools.ffprobe_error or 'executable not found'}")
    return str(tools.ffprobe)


def _find_tool(name: str) -> Path | None:
    executable_name = f"{name}.exe" if os.name == "nt" else name
    direct = shutil.which(name)
    if direct:
        return Path(direct).resolve()

    mise = shutil.which("mise")
    if mise:
        creation_flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        try:
            result = subprocess.run(
                [mise, "which", name],
                capture_output=True,
                text=True,
                check=True,
                timeout=5,
                creationflags=creation_flags,
            )
            candidate = Path(result.stdout.strip())
            if candidate.is_file():
                return candidate.resolve()
        except (OSError, subprocess.SubprocessError):
            pass

    if os.name == "nt":
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            install_root = Path(local_app_data) / "mise" / "installs" / "ffmpeg"
            candidates = sorted(
                install_root.glob(f"*/.mise-bins/{executable_name}"),
                reverse=True,
            )
            if candidates:
                return candidates[0].resolve()
    return None


def _runtime_directories(executable: Path) -> list[Path]:
    """Return executable and dependency directories, including mise's conda layout."""
    directories = [executable.parent]
    if executable.parent.name == ".mise-bins":
        install_root = executable.parent.parent
        conda_library_bin = install_root / "Library" / "bin"
        if conda_library_bin.is_dir():
            directories.insert(0, conda_library_bin)
        directories.append(install_root)
    return directories


def _prepend_process_path(directories: list[Path]) -> None:
    current = [part for part in os.environ.get("PATH", "").split(os.pathsep) if part]
    normalized = {os.path.normcase(os.path.abspath(part)) for part in current}
    additions: list[str] = []
    for directory in directories:
        text = str(directory)
        key = os.path.normcase(os.path.abspath(text))
        if directory.is_dir() and key not in normalized:
            additions.append(text)
            normalized.add(key)
    if additions:
        os.environ["PATH"] = os.pathsep.join(additions + current)


def _validate_tool(executable: Path | None) -> str:
    if executable is None:
        return "not found"
    creation_flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    try:
        result = subprocess.run(
            [str(executable), "-version"],
            capture_output=True,
            timeout=8,
            creationflags=creation_flags,
        )
    except subprocess.TimeoutExpired:
        return "timed out while starting"
    except OSError as exc:
        return f"could not start ({exc})"
    if result.returncode:
        return f"could not start (exit code {result.returncode})"
    return ""
