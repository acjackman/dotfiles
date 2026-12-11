"""Keybind sources. Each module exposes ``collect(home) -> (rows, coverage)``.

``home`` is the directory holding deployed configs (``$HOME`` normally, a
fixture dir in tests), so the doctor reads what's actually on this machine.
"""

from __future__ import annotations

from pathlib import Path

from ..model import Coverage, Row
from . import contexts, hammerspoon, rex

SOURCES = (hammerspoon, rex, contexts)


def collect_all(home: Path) -> tuple[list[Row], list[Coverage]]:
    rows: list[Row] = []
    coverage: list[Coverage] = []
    for src in SOURCES:
        r, c = src.collect(home)
        rows.extend(r)
        coverage.extend(c)
    return rows, coverage
