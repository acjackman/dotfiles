"""AeroSpace: ``[mode.<name>.binding]`` tables.

Modes other than ``main`` are entered by a binding whose command is
``mode <name>``; their bindings come out as sequences after that chord
(``alt+shift+; r``), like the tmux prefix.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

from .. import chords
from ..model import Coverage, Row, When

TARGET = ".config/aerospace/aerospace.toml"
APP = "AeroSpace"
BUNDLE = "bobko.aerospace"

KEYS = {
    "slash": "/",
    "comma": ",",
    "period": ".",
    "minus": "-",
    "equal": "=",
    "semicolon": ";",
    "quote": "'",
    "backtick": "`",
    "backslash": "\\",
    "leftSquareBracket": "[",
    "rightSquareBracket": "]",
    "esc": "escape",
    "backspace": "delete",
    "enter": "return",
}


def parse(binding: str) -> str:
    *mods, k = binding.split("-")
    return chords.chord(mods, KEYS.get(k, k))


def collect(home: Path, repo: Path | None = None) -> tuple[list[Row], list[Coverage]]:
    path = home / TARGET
    if not path.is_file():
        return [], [Coverage(APP, "unavailable", f"~/{TARGET} not found")]
    try:
        data = tomllib.loads(path.read_text())
    except tomllib.TOMLDecodeError as e:
        return [], [Coverage(APP, "unavailable", f"cannot parse: {e}")]
    rows = build_rows(data, f"~/{TARGET}")
    return rows, [Coverage(APP, "scanned", f"~/{TARGET}", len(rows))]


def _commands(cmd: str | list[str]) -> list[str]:
    return [cmd] if isinstance(cmd, str) else list(cmd)


def build_rows(data: dict, label: str) -> list[Row]:
    modes = {name: (m or {}).get("binding") or {} for name, m in (data.get("mode") or {}).items()}
    # Breadth-first from main, so each mode gets the shortest prefix.
    prefix: dict[str, str] = {"main": ""}
    queue = ["main"]
    while queue:
        mode = queue.pop(0)
        for b, cmd in modes.get(mode, {}).items():
            for c in _commands(cmd):
                parts = c.split()
                if len(parts) == 2 and parts[0] == "mode" and parts[1] not in prefix:
                    prefix[parts[1]] = f"{prefix[mode]} {parse(b)}".strip()
                    queue.append(parts[1])

    rows: list[Row] = []
    for mode, bindings in modes.items():
        if mode not in prefix:
            continue
        for b, cmd in bindings.items():
            cmds = _commands(cmd)
            chord = f"{prefix[mode]} {parse(b)}".strip()
            enters = [c.split()[1] for c in cmds if c.startswith("mode ") and c.split()[1] != "main"]
            kind = "prefix" if enters and len(cmds) == 1 else "bind"
            action = "; ".join(c for c in cmds if c != "mode main") or "back to main mode"
            if mode != "main" and "mode main" not in cmds and not enters:
                action += " (stays in mode)"
            rows.append(Row("global", APP, chord, action, kind=kind, when=When(), source=label))
    return rows
