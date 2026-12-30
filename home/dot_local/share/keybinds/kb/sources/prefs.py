"""Global hotkeys apps keep in their preferences, read live.

Scans ``~/Library/Preferences`` for values in shapes that only shortcut
libraries write: KeyboardShortcuts' ``{"carbonKeyCode", "carbonModifiers"}``
JSON, MASShortcut archives, ``{"keyCode", "modifierFlags"}`` JSON,
CleanShot's ``LAVA*`` carbon JSON and Raycast's ``Command-122``. Anything
else is skipped unread, and values are never printed, since prefs also hold
license keys and tokens. Only apps installed in the app dirs (and their
helper apps) count, so leftover prefs of removed apps stay out. Sandboxed
apps' prefs come from ``defaults export``, since their containers are
closed to other processes. Apps with their own source aren't scanned here.
"""

from __future__ import annotations

import json
import os
import plistlib
import re
import shutil
import subprocess
import tomllib
from pathlib import Path
from typing import Any
from xml.parsers.expat import ExpatError

from .. import decoders
from ..model import Coverage, Row, When

PREFS = "Library/Preferences"
DEFAULTS_DIR = ".local/state/dotfiles/defaults"
COVERAGE = "App prefs"
LIVE = True

# Domains a dedicated source already reads.
SKIP = {
    "com.apple.symbolichotkeys",
    "com.1password.1password",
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


# Helper apps inside a bundle keep their own prefs (Timing's shortcut lives in
# TimingHelper's); they count as the parent app.
HELPERS = ("Contents/Library/LoginItems", "Contents/Helpers", "Contents/Library/Helpers")


def _load_plist(data: bytes) -> object | None:
    """Parsed plist, or None for one plistlib can't read.

    Malformed XML raises ExpatError, and a date outside plistlib's pattern
    (a negative year in some apps' exported prefs) AttributeError.
    """
    try:
        return plistlib.loads(data)
    except (plistlib.InvalidFileException, ValueError, ExpatError, AttributeError, OverflowError):
        return None


def _bundle(app: Path) -> tuple[str | None, str]:
    try:
        info = _load_plist((app / "Contents/Info.plist").read_bytes())
    except OSError:
        return None, app.stem
    if not isinstance(info, dict):
        return None, app.stem
    return info.get("CFBundleIdentifier"), info.get("CFBundleDisplayName") or info.get("CFBundleName") or app.stem


def installed(home: Path) -> dict[str, str]:
    """Bundle id → app name for apps in the app dirs, helpers included."""
    out: dict[str, str] = {}
    for d in app_dirs(home):
        for app in d.glob("*.app") if d.is_dir() else []:
            bid, name = _bundle(app)
            if bid:
                out[bid] = name
            for h in HELPERS:
                for helper in (app / h).glob("*.app"):
                    hid, _ = _bundle(helper)
                    if hid:
                        out.setdefault(hid, name)
    return out


def _via_cfprefsd(domain: str) -> dict | None:
    """A sandboxed app's prefs: its container is closed to other apps, cfprefsd isn't."""
    try:
        res = subprocess.run(["defaults", "export", domain, "-"], capture_output=True, timeout=10, check=False)
        data = _load_plist(res.stdout) if res.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None
    return data if isinstance(data, dict) and data else None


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
    direct = {f.stem: f for f in prefs.glob("*.plist")}
    # cfprefsd answers for the real user only, not a fixture home.
    live_user = home.resolve() == Path.home().resolve()
    for domain in sorted(apps):
        if domain in SKIP:
            continue
        f = direct.get(domain)
        if f is not None:
            try:
                data = _load_plist(f.read_bytes())
            except OSError:
                continue
            where = f"~/{PREFS}/{f.name}"
        elif live_user and shutil.which("defaults"):
            data = _via_cfprefsd(domain)
            where = f"defaults {domain}"
        else:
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
                source=f"{where}#{key}", managed=key in managed.get(domain, set()),
            ))
            found.add(name)
    detail = f"{', '.join(sorted(found)) or 'nothing'}" + ("" if live_user else " (sandboxed apps not read: not the live user)")
    return rows, [Coverage(COVERAGE, "scanned", detail, len(rows))]
