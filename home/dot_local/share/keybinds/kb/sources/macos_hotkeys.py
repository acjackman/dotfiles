"""macOS symbolic hotkeys as turned off by ``macos-hotkeys-guard``.

Reads the guard from the repo, as text: each ``"id [char keycode mods]"``
entry in its ``hotkeys`` list disables that id. Entries without a binding take
it from Apple's defaults below. ``macos_live`` compares it with what the live
plist holds.
"""

from __future__ import annotations

import re
from pathlib import Path

from .. import chords, decoders
from ..model import Coverage, Row

SCRIPT = "home/dot_local/bin/executable_macos-hotkeys-guard"
APP = "macOS"

# id: (default chord or None, action). From home/dot_config/macos/CLAUDE.md.
DEFAULTS: dict[int, tuple[str | None, str]] = {
    32: ("ctrl+up", "Mission Control: all windows"),
    33: ("ctrl+down", "Mission Control: app windows"),
    34: (None, "Show Desktop"),
    35: (None, "Dashboard"),
    60: ("ctrl+space", "Select previous input source"),
    28: ("shift+cmd+3", "Save screen to file"),
    29: ("ctrl+shift+cmd+3", "Copy screen"),
    30: ("shift+cmd+4", "Save area to file"),
    31: ("ctrl+shift+cmd+4", "Copy area"),
    61: ("ctrl+alt+space", "Select next input source"),
    64: ("cmd+space", "Show Spotlight search"),
    65: ("alt+cmd+space", "Show Spotlight window"),
    79: ("ctrl+left", "Move to Space left"),
    81: ("ctrl+right", "Move to Space right"),
    118: ("ctrl+1", "Switch to Desktop 1"),
    119: ("ctrl+2", "Switch to Desktop 2"),
    160: (None, "Launchpad"),
    175: (None, "Show Notification Center"),
    179: ("ctrl+cmd+space", "Emoji & Symbols"),
    184: ("shift+cmd+5", "Screenshot and recording options"),
    98: ("shift+cmd+/", "Show Help menu"),
}

# Every entry disables its id; group 1 is the id, 2-4 the optional binding.
LINE = re.compile(r'^\s*"(\d+)(?:\s+(\d+)\s+(\d+)\s+(\d+))?"')


def collect(home: Path, repo: Path | None = None) -> tuple[list[Row], list[Coverage]]:
    if repo is None or not (repo / SCRIPT).is_file():
        return [], [Coverage(APP, "unavailable", "no chezmoi source repo to read macos-hotkeys-guard from")]
    rows = build_rows((repo / SCRIPT).read_text(), SCRIPT)
    return rows, [Coverage(APP, "scanned", SCRIPT, len(rows))]


def build_rows(text: str, label: str) -> list[Row]:
    rows: list[Row] = []
    for raw in text.splitlines():
        m = LINE.match(raw)
        if not m:
            continue
        hid, enabled = int(m.group(1)), False
        default, action = DEFAULTS.get(hid, (None, f"symbolic hotkey {hid}"))
        if m.group(2):
            chord = decoders.nsevent_chord(int(m.group(3)), int(m.group(4)))
        elif default:
            chord = chords.parse_chord(default)
        else:
            chord = f"(none: id {hid})"
        rows.append(Row("os", APP, chord, action, enabled=enabled, source=f"{label}#id {hid}"))
    return rows
