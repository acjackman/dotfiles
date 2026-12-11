"""macOS symbolic hotkeys as set by ``run_onchange_after_set-hotkeys.sh.tmpl``.

The script never deploys (it's a run script), so this reads it from the repo,
as text: its ``set_hotkey`` lines carry no template syntax. Lines that only
toggle ``enabled`` take the binding from Apple's defaults below. What the
live plist holds is a later check (phase 3).
"""

from __future__ import annotations

import re
from pathlib import Path

from .. import chords, decoders
from ..model import Coverage, Row

SCRIPT = "home/dot_config/macos/run_onchange_after_set-hotkeys.sh.tmpl"
APP = "macOS"

# id: (default chord or None, action). From home/dot_config/macos/CLAUDE.md.
DEFAULTS: dict[int, tuple[str | None, str]] = {
    32: ("ctrl+up", "Mission Control: all windows"),
    33: ("ctrl+down", "Mission Control: app windows"),
    34: (None, "Show Desktop"),
    35: (None, "Dashboard"),
    44: (None, "Show Help menu"),
    60: ("ctrl+space", "Select previous input source"),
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
}

LINE = re.compile(r"^\s*set_hotkey\s+(\d+)\s+([01])(?:\s+(\d+)\s+(\d+)\s+(\d+))?")


def collect(home: Path, repo: Path | None = None) -> tuple[list[Row], list[Coverage]]:
    if repo is None or not (repo / SCRIPT).is_file():
        return [], [Coverage(APP, "unavailable", "no chezmoi source repo to read the hotkeys script from")]
    rows = build_rows((repo / SCRIPT).read_text(), SCRIPT)
    return rows, [Coverage(APP, "scanned", f"{SCRIPT} (live plist not checked yet)", len(rows))]


def build_rows(text: str, label: str) -> list[Row]:
    rows: list[Row] = []
    for raw in text.splitlines():
        m = LINE.match(raw)
        if not m:
            continue
        hid, enabled = int(m.group(1)), m.group(2) == "1"
        default, action = DEFAULTS.get(hid, (None, f"symbolic hotkey {hid}"))
        if m.group(3):
            chord = decoders.nsevent_chord(int(m.group(4)), int(m.group(5)))
        elif default:
            chord = chords.parse_chord(default)
        else:
            chord = f"(none: id {hid})"
        rows.append(Row("os", APP, chord, action, enabled=enabled, source=f"{label}#id {hid}"))
    return rows
