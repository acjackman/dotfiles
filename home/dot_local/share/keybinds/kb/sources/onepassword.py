"""1Password's global shortcuts, from the repo's list, checked against the app.

1Password keeps its shortcuts as ``keybinds.*`` keys in a ``settings.json``
inside its group container, and signs each stored one (``authTags``), so
chezmoi can't set them. ``~/.config/keybinds/1password.toml`` says what they
should be. When the settings file is readable (macOS closes the group
container to processes without Full Disk Access) the rows come from the app
and any setting that differs from the list is reported as drift; otherwise
they come from the list. Only ``keybinds.*`` values are read.
"""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path

from .. import chords
from ..model import Coverage, Row

TARGET = ".config/keybinds/1password.toml"
SETTINGS = (
    "Library/Group Containers/2BUA8C4S2C.com.1password/Library/Application Support/1Password/Data/settings/settings.json"
)
APP = "1Password"

MODS = {
    "commandorcontrol": "cmd",
    "cmdorctrl": "cmd",
    "command": "cmd",
    "cmd": "cmd",
    "super": "cmd",
    "meta": "cmd",
    "control": "ctrl",
    "ctrl": "ctrl",
    "alt": "alt",
    "option": "alt",
    "shift": "shift",
}
# 1Password writes the key as ``[<physical key>]<label>``: ``[\]\``.
PHYSICAL = re.compile(r"^\[(.+?)\]")


def accelerator(value: str) -> str | None:
    """``Shift+CommandOrControl+[\\]\\`` → ``shift+cmd+\\``; '' → None."""
    s = value.strip()
    if not s:
        return None
    if s.endswith("++"):
        parts, key = s[:-2].split("+"), "+"
    else:
        *parts, key = s.split("+")
    if m := PHYSICAL.match(key):
        key = m.group(1)
    mods = []
    for p in parts:
        if p.lower() not in MODS:
            raise ValueError(f"unknown modifier {p!r} in {value!r}")
        mods.append(MODS[p.lower()])
    return chords.chord(mods, "+" if key.lower() == "plus" else key)


def _wanted(text: str) -> str | None:
    return chords.parse_chord(text) if text.strip() else None


def _show(chord: str | None) -> str:
    return chord or "none"


def collect(home: Path, repo: Path | None = None) -> tuple[list[Row], list[Coverage]]:
    path = home / TARGET
    if not path.is_file():
        return [], [Coverage(APP, "unavailable", f"~/{TARGET} not found")]
    try:
        spec = (tomllib.loads(path.read_text()).get("keybinds") or {})
        wanted = {k: (str(v.get("action") or k), _wanted(v.get("chord", "")), _wanted(v.get("default", ""))) for k, v in spec.items()}
    except (tomllib.TOMLDecodeError, ValueError, AttributeError) as e:
        return [], [Coverage(APP, "unavailable", f"~/{TARGET}: {e}")]

    live: dict[str, object] | None = None
    note = ""
    settings = home / SETTINGS
    try:
        data = json.loads(settings.read_text())
        live = {k: v for k, v in data.items() if k.startswith("keybinds.")} if isinstance(data, dict) else None
    except FileNotFoundError:
        note = "1Password settings not found: drift not checked"
    except PermissionError:
        note = "1Password settings not readable (needs Full Disk Access, e.g. run from Rex): drift not checked"
    except (OSError, ValueError) as e:
        note = f"1Password settings unreadable ({e.__class__.__name__}): drift not checked"

    rows: list[Row] = []
    drift: list[str] = []
    for key, (action, want, default) in wanted.items():
        chord = want
        source = f"~/{TARGET}#{key}"
        if live is not None:
            stored = live.get(f"keybinds.{key}")
            try:
                chord = accelerator(stored) if isinstance(stored, str) else default
            except ValueError as e:
                drift.append(str(e))
                continue
            source = f"1Password settings.json#keybinds.{key}"
            if chord != want:
                drift.append(f"{action} is {_show(chord)}, the list wants {_show(want)}")
        if chord:
            rows.append(Row("global", APP, chord, action, source=source))
    if drift:
        detail = "drift from ~/" + TARGET + ": " + "; ".join(drift) + " (set it in 1Password → Settings → Keyboard Shortcuts)"
        return rows, [Coverage(APP, "partial", detail, len(rows))]
    if live is None:
        return rows, [Coverage(APP, "partial", f"~/{TARGET}; {note}", len(rows))]
    return rows, [Coverage(APP, "scanned", "1Password settings.json, matches ~/" + TARGET, len(rows))]
