"""yazi: ``keymap.toml`` keymap, prepend_keymap and append_keymap entries."""

from __future__ import annotations

import tomllib
from pathlib import Path

from .. import chords
from ..model import Coverage, Row, When
from ._util import missing, short

TARGET = ".config/yazi/keymap.toml"
APP = "yazi"


def collect(home: Path, repo: Path | None = None) -> tuple[list[Row], list[Coverage]]:
    path = home / TARGET
    if not path.is_file():
        return [], [missing(APP, TARGET)]
    try:
        data = tomllib.loads(path.read_text())
    except tomllib.TOMLDecodeError as e:
        return [], [Coverage(APP, "unavailable", f"cannot parse: {e}")]
    rows: list[Row] = []
    for section, table in data.items():
        if not isinstance(table, dict):
            continue
        mode = None if section in ("mgr", "manager") else section
        for list_name in ("prepend_keymap", "keymap", "append_keymap"):
            for entry in table.get(list_name) or []:
                on = entry.get("on")
                if not on:
                    continue
                seq = " ".join(chords.vim_keys(k) for k in (on if isinstance(on, list) else [on]))
                run = entry.get("run") or ""
                action = entry.get("desc") or short("; ".join(run) if isinstance(run, list) else run)
                rows.append(Row("tui", APP, seq, action, when=When(fg_proc_in=["yazi"], mode=mode), source=f"~/{TARGET}"))
    return rows, [Coverage(APP, "scanned", f"~/{TARGET} (overrides only)", len(rows))]
