# MediaSpectre

MediaSpectre is a windowed PySide6 application for browsing image and video files, viewing their thumbnails, and inspecting or editing embedded metadata.

The interface uses the active platform's native Qt style. It does not install an application stylesheet, color theme, font override, or forced Qt style. A compact folder bar sits above a two-pane media and properties workspace.

## What it includes

- A folder bar for choosing or entering a folder on the computer.
- A thumbnail grid that receives most of the workspace.
- A resizable properties pane for the selected media item.
- Separate `QThread` workers for media discovery and thumbnail decoding, so items appear before their thumbnails are ready.
- A third background worker for metadata reads and writes, keeping FFprobe and file operations away from the interface thread.
- Embedded metadata reads and edits routed exclusively through [ihmily/metatoolkit](https://github.com/ihmily/metatoolkit).

MetaToolkit currently supports JPG, JPEG, PNG, MP4, MOV, MKV, and AVI for this workflow. Video metadata and video thumbnails require `ffmpeg` and `ffprobe`. MediaSpectre discovers ordinary and mise-managed installations, adds any required conda DLL directory to its process environment, and verifies that both commands can actually start.

## Setup

This project uses Python 3.12 and `uv`:

```powershell
uv sync --dev
uv run mediaspectre
```

You can also launch it as a module:

```powershell
uv run python -m mediaspectre
```

## Using the app

1. Choose **Browse…**, or enter a folder path and press **Enter**. Use **Ctrl+O** to open the folder chooser and **F5** to refresh the current folder.
2. Grid items are discovered first; thumbnails fill in independently as they are decoded.
3. Select one item to load its embedded and technical metadata into the properties table.
4. Double-click an editable `Metadata.*` value, or use **Add field** / **Remove field**.
5. Select **Save metadata as…** to create a new file containing the edited metadata.

MediaSpectre intentionally writes to a new file rather than modifying the source in place. Image edits are written with MetaToolkit's image API, and video edits use its video API.

## Tests

```powershell
uv run pytest
```

## Video tool troubleshooting

Finding an executable is not enough on Windows: some mise FFmpeg builds also require DLLs from the installation's `Library\\bin` directory. MediaSpectre detects that layout automatically. If a video operation reports that either tool is unavailable, run these commands from the same environment used to start the app:

```powershell
ffmpeg -version
ffprobe -version
```
