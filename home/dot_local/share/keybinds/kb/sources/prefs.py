"""Global hotkeys apps keep in their preferences, read live.

Scans ``~/Library/Preferences`` for values in shapes that only shortcut
libraries write: KeyboardShortcuts' ``{"carbonKeyCode", "carbonModifiers"}``
JSON, MASShortcut archives, ``{"keyCode", "modifierFlags"}`` JSON,
CleanShot's ``LAVA*`` carbon JSON and Raycast's ``Command-122``. Anything
else is skipped unread, and values are never printed, since prefs also hold
license keys and tokens. Only apps installed in the app dirs count, so
leftover prefs of removed apps stay out. Apps with their own source, and
sandboxed apps (their prefs live in containers), aren't scanned here.
"""

from __future__ import annotations

import json
import os
import plistlib
import re
import tomllib
from pathlib import Path
from typing import Any

from .. import decoders
from ..model import Coverage, Row, When

PREFS = "Library/Preferences"
DEFAULTS_DIR = ".local/state/dotfiles/defaults"
COVERAGE = "App prefs"
LIVE = True

# Domains a dedicated source already reads.
SKIP = {
    "com.apple.symbolichotkeys",
    "com.contextsformac.Contexts",
    "com.brnbw.Tuna",
    "com.superlogical.rex",
}
RAYCAST = re.compile(r"((?:Command|Control|Option|Shift|Function)-)*(\d+)")
RAYCAST_MODS = {"Command": "cmd", "Control": "ctrl", "Option": "alt", "Shift": "shift", "Function": "fn"}
# CleanShot's global hotkeys; its other LAVA* keys act inside the annotate
# editor or a capture overlay.
CLEANSHOT_GLOBAL = re.compile(r"^LAVA(take|qao|toggle|open|capture|record|show|hide|pin)")
CLEANSHOT = "pl.maketheweb.cleanshotx"


def app_dirs(home: Path) -> list[Path]:
    env = os.environ.get("KEYBINDS_APP_DIRS")
    if env is not None:
        return [Path(p).expanduser() for p in env.split(":") if p]
    return [Path("/Applications"), Path("/Applications/Setapp"), home / "Applications"]


def installed(home: Path) -> dict[str, str]:
    """Bundle id → app name for apps in the app dirs."""
    out: dict[str, str] = {}
    for d in app_dirs(home):
        for app in d.glob("*.app") if d.is_dir() else []:
            try:
                info = plistlib.loads((app / "Contents/Info.plist").read_bytes())
            except (OSError, plistlib.InvalidFileException, ValueError):
                continue
            if bid := info.get("CFBundleIdentifier"):
                out[bid] = info.get("CFBundleDisplayName") or info.get("CFBundleName") or app.stem
    return out


def managed_keys(home: Path) -> dict[str, set[str]]:
    """Domain → keys the chezmoi defaults TOMLs manage."""
    out: dict[str, set[str]] = {}
    d = home / DEFAULTS_DIR
    for f in d.glob("*.toml") if d.is_dir() else []:
        try:
            data = tomllib.loads(f.read_text())
        except (tomllib.TOMLDecodeError, OSError):
            continue
        if isinstance(data.get("domain"), str):
            out.setdefault(data["domain"], set()).update((data.get("values") or {}).keys())
    return out


def _from_obj(o: Any) -> str | None:
    if not isinstance(o, dict):
        return None
    if isinstance(o.get("shortcut"), dict):
        o = o["shortcut"]
    kc = o.get("carbonKeyCode", o.get("carbonKey"))
    if isinstance(kc, int) and kc >= 0 and isinstance(o.get("carbonModifiers"), int):
        return decoders.carbon_chord(kc, o["carbonModifiers"])
    kc = o.get("keyCode")
    if isinstance(kc, int) and kc >= 0 and isinstance(o.get("modifierFlags"), int):
        return decoders.nsevent_chord(kc, o["modifierFlags"])
    return None


def decode(value: Any) -> str | None:
    """A chord if ``value`` is a shortcut in a known shape, else None."""
    if isinstance(value, bytes):
        if value.startswith(b"bplist"):
            try:
                return decoders.mas_shortcut(decoders.keyed_archive(value))
            except (KeyError, IndexError, TypeError, ValueError, AttributeError, plistlib.InvalidFileException):
                return None
        try:
            value = value.decode()
        except UnicodeDecodeError:
            return None
    if isinstance(value, dict):
        return _from_obj(value)
    if not isinstance(value, str) or len(value) > 500:
        return None
    s = value.strip()
    if m := RAYCAST.fullmatch(s):
        if not m.group(1):
            return None  # a bare number isn't a shortcut
        mods = [RAYCAST_MODS[p] for p in s.split("-")[:-1]]
        return decoders._chord(mods, decoders.key_name(int(m.group(2))))
    if s.startswith("{") and "arbon" in s or "keyCode" in s:
        try:
            return _from_obj(json.loads(s.replace('\\"', '"')))
        except ValueError:
            return None
    return None


def humanize(key: str) -> str:
    k = re.sub(r"^(KeyboardShortcuts_|LAVA|shortcut\.)", "", key)
    k = re.sub(r"(Shortcut|Hotkey|JSON)+$", "", k) or key
    words = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", k).replace("_", " ").replace("-", " ")
    return " ".join(words.split()).lower()


def collect(home: Path, repo: Path | None = None) -> tuple[list[Row], list[Coverage]]:
    prefs = home / PREFS
    if not prefs.is_dir():
        return [], [Coverage(COVERAGE, "unavailable", f"~/{PREFS} not found")]
    apps = installed(home)
    managed = managed_keys(home)
    rows: list[Row] = []
    seen: set[tuple[str, str, str]] = set()
    found: set[str] = set()
    for f in sorted(prefs.glob("*.plist")):
        domain = f.stem
        if domain in SKIP or domain not in apps:
            continue
        try:
            data = plistlib.loads(f.read_bytes())
        except (OSError, plistlib.InvalidFileException, ValueError):
            continue
        if not isinstance(data, dict):
            continue
        name = apps[domain]
        items = list(data.items())
        for key, value in items:
            chord = decode(value)
            if chord is None and isinstance(value, dict):
                items.extend((f"{key}/{k}", v) for k, v in value.items() if not isinstance(v, dict))
                continue
            if chord is None:
                continue
            action = humanize(key.rsplit("/", 1)[-1])
            if (name, chord, action) in seen:
                continue
            seen.add((name, chord, action))
            if domain == CLEANSHOT:
                local = not CLEANSHOT_GLOBAL.match(key)
            else:
                local = "+" not in chord and not chord.startswith(("right_", "left_", "f"))
            # In-app keys depend on which editor or overlay is up: the app's call.
            when = When(app_in=[domain], expr="in-app context") if local else When()
            rows.append(Row(
                "app" if local else "global", name, chord, action, when=when,
                source=f"~/{PREFS}/{f.name}#{key}", managed=key in managed.get(domain, set()),
            ))
            found.add(name)
    detail = f"{', '.join(sorted(found)) or 'nothing'} (sandboxed apps' containers not scanned)"
    return rows, [Coverage(COVERAGE, "scanned", detail, len(rows))]
