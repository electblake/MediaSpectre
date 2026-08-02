"""MediaSpectre desktop application."""

from __future__ import annotations


def main() -> int:
    """Start the windowed MediaSpectre application."""
    from mediaspectre.application import run

    return run()


__all__ = ["main"]
