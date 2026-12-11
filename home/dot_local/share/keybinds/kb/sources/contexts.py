"""Contexts (window switcher): search shortcut and switcher shortcuts.

Read from the defaults TOML, whose deployed copy holds the live values
(``defaults-sync.py snapshot`` rewrites it before every chezmoi command).
"""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

from .. import decoders
from ..model import Coverage, Row

TARGET = ".local/state/dotfiles/defaults/contexts.toml"
APP = "Contexts"


def collect(home: Path, repo: Path | None = None) -> tuple[list[Row], list[Coverage]]:
    path = home / TARGET
    if not path.is_file():
        return [], [Coverage(APP, "unavailable", f"~/{TARGET} not found")]
    values = tomllib.loads(path.read_text()).get("values", {})
    try:
        rows = build_rows(values)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError) as e:
        # malformed archive: report, don't crash the doctor
        return [], [Coverage(APP, "unavailable", f"cannot decode: {e}")]
    return rows, [Coverage(APP, "scanned", f"~/{TARGET}", len(rows))]


def _data(values: dict[str, Any], key: str) -> bytes | None:
    v = values.get(key)
    if isinstance(v, dict) and "data" in v:
        return bytes.fromhex(v["data"])
    return None


def build_rows(values: dict[str, Any]) -> list[Row]:
    src = f"~/{TARGET}"
    rows: list[Row] = []
    search = _data(values, "CTPreferenceSearchShortcutModal")
    if search:
        ch = decoders.mas_shortcut(decoders.keyed_archive(search))
        if ch:
            rows.append(Row("global", APP, ch, "search windows", source=f"{src}#CTPreferenceSearchShortcutModal"))
    switchers = _data(values, "CTPreferenceSwitchers")
    if switchers:
        for i, sw in enumerate(decoders.keyed_archive(switchers) or [], start=1):
            enabled = bool(sw.get("enabled"))
            for field, verb in (("nextShortcut", "next"), ("previousShortcut", "previous")):
                ch = decoders.mas_shortcut(sw.get(field))
                if ch:
                    rows.append(
                        Row(
                            "global",
                            APP,
                            ch,
                            f"switcher {i}: {verb} window",
                            source=f"{src}#CTPreferenceSwitchers[{i}].{field}",
                            enabled=enabled,
                        )
                    )
    return rows
