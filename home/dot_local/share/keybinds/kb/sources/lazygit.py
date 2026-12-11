"""lazygit: ``keybinding`` overrides and ``customCommands`` (defaults not listed)."""

from __future__ import annotations

from pathlib import Path

from .. import chords, miniyaml
from ..model import Coverage, Row, When
from ._util import missing, short

TARGET = ".config/lazygit/config.yml"
APP = "lazygit"


def _when(context: str | None) -> When:
    mode = None if context in (None, "", "universal", "global") else context
    return When(fg_proc_in=["lazygit"], mode=mode)


def collect(home: Path, repo: Path | None = None) -> tuple[list[Row], list[Coverage]]:
    path = home / TARGET
    if not path.is_file():
        return [], [missing(APP, TARGET)]
    try:
        data = miniyaml.loads(path.read_text()) or {}
    except (ValueError, IndexError) as e:
        return [], [Coverage(APP, "unavailable", f"cannot parse: {e}")]
    src = f"~/{TARGET}"
    rows: list[Row] = []
    for section, binds in (data.get("keybinding") or {}).items():
        for action, key in (binds or {}).items():
            for k in key if isinstance(key, list) else [key]:
                if not k or k == "<disabled>":
                    continue
                rows.append(Row("tui", APP, chords.vim_keys(str(k)), action, when=_when(section), source=src))
    for cmd in data.get("customCommands") or []:
        if not isinstance(cmd, dict) or not cmd.get("key"):
            continue
        action = cmd.get("description") or short(cmd.get("command") or "custom command")
        for ctx in str(cmd.get("context") or "global").split(","):
            rows.append(Row("tui", APP, chords.vim_keys(str(cmd["key"])), action, when=_when(ctx.strip()), source=src))
    return rows, [Coverage(APP, "scanned", f"{src} (overrides only)", len(rows))]
