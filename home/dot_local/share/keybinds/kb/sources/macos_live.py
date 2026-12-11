"""macOS symbolic hotkeys as the live plist has them.

macOS upgrades re-enable shortcuts the set-hotkeys script turned off (the
input-source switch on ctrl+space has done it twice), so this reads
``com.apple.symbolichotkeys`` and reports each managed id whose state no
longer matches the script. Enabled hotkeys come out as rows, so one that
lands on a leader shows up as a conflict.
"""

from __future__ import annotations

import plistlib
from pathlib import Path

from .. import chords, decoders
from ..model import Coverage, Row
from .macos_hotkeys import DEFAULTS, LINE, SCRIPT

PLIST = "Library/Preferences/com.apple.symbolichotkeys.plist"
APP = "macOS"
COVERAGE = "macOS live"
LIVE = True
NO_KEY = 65535


def _flag(v: object) -> bool:
    """``defaults write -dict-add`` stores ``enabled = 0`` as the string "0"."""
    if isinstance(v, str):
        return v.strip().lower() not in ("", "0", "false", "no")
    return bool(v)


def managed_ids(repo: Path | None) -> dict[int, bool]:
    if repo is None or not (repo / SCRIPT).is_file():
        return {}
    out = {}
    for line in (repo / SCRIPT).read_text().splitlines():
        if m := LINE.match(line):
            out[int(m.group(1))] = m.group(2) == "1"
    return out


def collect(home: Path, repo: Path | None = None) -> tuple[list[Row], list[Coverage]]:
    path = home / PLIST
    if not path.is_file():
        return [], [Coverage(COVERAGE, "unavailable", f"~/{PLIST} not found")]
    try:
        hotkeys = plistlib.loads(path.read_bytes()).get("AppleSymbolicHotKeys") or {}
    except (plistlib.InvalidFileException, ValueError) as e:
        return [], [Coverage(COVERAGE, "unavailable", f"cannot parse: {e}")]
    managed = managed_ids(repo)
    rows: list[Row] = []
    drift: list[str] = []
    for sid, entry in hotkeys.items():
        try:
            hid = int(sid)
        except ValueError:
            continue
        enabled = _flag(entry.get("enabled"))
        default, action = DEFAULTS.get(hid, (None, f"symbolic hotkey {hid}"))
        if hid in managed and managed[hid] != enabled:
            want = "on" if managed[hid] else "off"
            drift.append(f"id {hid} ({action}) is {'on' if enabled else 'off'}, the script sets it {want}")
        if not enabled:
            continue
        params = (entry.get("value") or {}).get("parameters") or []
        if len(params) >= 3 and params[1] != NO_KEY:
            chord = decoders.nsevent_chord(int(params[1]), int(params[2]))
        elif default:
            chord = chords.parse_chord(default)
        else:
            continue
        rows.append(Row("os", APP, chord, action, source=f"~/{PLIST}#id {hid}", managed=hid in managed))
    if drift:
        fix = f'chezmoi execute-template < "$(chezmoi source-path)/{SCRIPT.removeprefix("home/")}" | bash'
        detail = "drift from the hotkeys script: " + "; ".join(drift) + f" (re-run it: {fix})"
        return rows, [Coverage(COVERAGE, "partial", detail, len(rows))]
    note = "" if managed else " (no repo: drift not checked)"
    return rows, [Coverage(COVERAGE, "scanned", f"~/{PLIST}{note}", len(rows))]
