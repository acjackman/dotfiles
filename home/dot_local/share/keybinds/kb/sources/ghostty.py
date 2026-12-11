"""Ghostty: ``keybind = [global:]trigger=action`` lines."""

from __future__ import annotations

from pathlib import Path

from .. import chords
from ..model import Coverage, Row, When
from ._util import missing

TARGET = ".config/ghostty/config"
APP = "Ghostty"
BUNDLE = "com.mitchellh.ghostty"

KEYS = {
    "grave_accent": "`",
    "minus": "-",
    "equal": "=",
    "bracket_left": "[",
    "bracket_right": "]",
    "backslash": "\\",
    "semicolon": ";",
    "quote": "'",
    "comma": ",",
    "period": ".",
    "slash": "/",
    "arrow_left": "left",
    "arrow_right": "right",
    "arrow_up": "up",
    "arrow_down": "down",
    "page_up": "pageup",
    "page_down": "pagedown",
    "backspace": "delete",
    "delete": "forwarddelete",
}
PREFIXES = ("global:", "all:", "unconsumed:", "performable:")


def _chord(trigger: str) -> str:
    parts = trigger.split("+")
    *mods, key = parts if not trigger.endswith("++") else [*trigger[:-2].split("+"), "+"]
    key = key.removeprefix("physical:").removeprefix("key_")
    key = key.removeprefix("digit_")
    return chords.chord(mods, KEYS.get(key, key))


def collect(home: Path, repo: Path | None = None) -> tuple[list[Row], list[Coverage]]:
    path = home / TARGET
    if not path.is_file():
        return [], [missing(APP, TARGET)]
    rows: list[Row] = []
    notes: list[str] = []
    for n, line in enumerate(path.read_text().splitlines(), 1):
        name, _, value = line.partition("=")
        name, value = name.strip(), value.strip()
        if name == "config-file":
            notes.append(f"config-file {value} not read")
            continue
        if name != "keybind" or not value:
            continue
        if value == "clear":
            notes.append(f"keybind = clear at line {n} (defaults dropped)")
            continue
        flags = set()
        while value.startswith(PREFIXES):
            p, _, value = value.partition(":")
            flags.add(p)
        trigger, _, action = value.rpartition("=")
        try:
            chord = " ".join(_chord(t) for t in trigger.split(">"))
        except ValueError as e:
            notes.append(f"line {n}: {e}")
            continue
        kind = "unbind" if action in ("ignore", "unbind") else "bind"
        glob = "global" in flags
        when = When() if glob else When(app_in=[BUNDLE])
        rows.append(Row("global" if glob else "terminal", APP, chord, action, kind=kind, when=when, source=f"~/{TARGET}:{n}"))
    status = "partial" if notes else "scanned"
    return rows, [Coverage(APP, status, "; ".join(notes) or f"~/{TARGET}", len(rows))]
