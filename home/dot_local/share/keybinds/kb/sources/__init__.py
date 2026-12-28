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
    ghdash,
    ghostty,
    hammerspoon,
    karabiner,
    lazygit,
    macos_hotkeys,
    macos_live,
    nvim,
    nvim_live,
    onepassword,
    prefs,
    rex,
    slack,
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
    onepassword,
    slack,
    hammerspoon,
    tuna,
    aerospace,
    vscode,
    rex,
    ghostty,
    tmux,
    zsh,
    nvim,
    nvim_live,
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
        replaces = getattr(src, "REPLACES", None)
        if replaces and any(x.status == "scanned" for x in c):
            # A live view of the same app beats the static read, except where
            # the two disagree: a repo map something else overrode at runtime
            # stays, so the engine pairs it with the winner.
            rows = [x for x in rows if x.app != replaces or _overridden(x, r)]
            coverage = [x for x in coverage if x.source != replaces]
        rows.extend(r)
        coverage.extend(c)
    return rows, coverage


# Static actions that only say "something is mapped here", too vague to compare.
_VAGUE = {"plugin key", "lua function"}


def _overridden(static: Row, live: list[Row]) -> bool:
    if static.kind != "bind" or static.action in _VAGUE or static.when.expr:
        return False
    winner = next((x for x in live if x.chord == static.chord and x.when.mode == static.when.mode), None)
    return winner is not None and winner.action != static.action
