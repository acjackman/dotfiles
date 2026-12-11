"""gh-dash: ``keybindings`` per view."""

from __future__ import annotations

from pathlib import Path

from .. import chords, miniyaml
from ..model import Coverage, Row, When
from ._util import missing, short

TARGET = ".config/gh-dash/config.yml"
APP = "gh-dash"


def collect(home: Path, repo: Path | None = None) -> tuple[list[Row], list[Coverage]]:
    path = home / TARGET
    if not path.is_file():
        return [], [missing(APP, TARGET)]
    try:
        data = miniyaml.loads(path.read_text()) or {}
    except (ValueError, IndexError) as e:
        return [], [Coverage(APP, "unavailable", f"cannot parse: {e}")]
    rows: list[Row] = []
    for view, binds in (data.get("keybindings") or {}).items():
        for b in binds or []:
            if not isinstance(b, dict) or b.get("key") is None:
                continue
            action = b.get("name") or b.get("builtin") or short(b.get("command") or "")
            mode = None if view == "universal" else view
            key = chords.vim_keys(str(b["key"]))
            rows.append(Row("tui", APP, key, action, when=When(fg_proc_in=["gh-dash"], mode=mode), source=f"~/{TARGET}"))
    return rows, [Coverage(APP, "scanned", f"~/{TARGET} (overrides only)", len(rows))]
