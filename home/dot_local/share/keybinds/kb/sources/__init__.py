"""Keybind sources. Each module exposes ``collect(home, repo) -> (rows, coverage)``.

``home`` is the directory holding deployed configs (``$HOME`` normally, a
rendered tree for the export, a fixture dir in tests), so the doctor reads
what's actually on this machine. ``repo`` is the chezmoi repo root, for
sources that never deploy (run scripts, goku's EDN); ``None`` skips them.
"""

from __future__ import annotations

from pathlib import Path

from ..model import Coverage, Row
from . import (
    aerospace,
    contexts,
    ghdash,
    ghostty,
    hammerspoon,
    karabiner,
    lazygit,
    macos_hotkeys,
    macos_live,
    nvim,
    prefs,
    rex,
    tmux,
    tuna,
    vscode,
    yazi,
    zsh,
)

SOURCES = (
    karabiner,
    macos_hotkeys,
    macos_live,
    prefs,
    hammerspoon,
    tuna,
    aerospace,
    contexts,
    vscode,
    rex,
    ghostty,
    tmux,
    zsh,
    nvim,
    lazygit,
    yazi,
    ghdash,
)


def collect_all(home: Path, repo: Path | None = None, live: bool = True) -> tuple[list[Row], list[Coverage]]:
    """``live=False`` skips sources that read app state rather than config (the export)."""
    rows: list[Row] = []
    coverage: list[Coverage] = []
    for src in SOURCES:
        if not live and getattr(src, "LIVE", False):
            continue
        r, c = src.collect(home, repo)
        rows.extend(r)
        coverage.extend(c)
    return rows, coverage
