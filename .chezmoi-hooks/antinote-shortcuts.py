#!/usr/bin/env python3
"""Enforce Antinote keyboard shortcuts that chezmoi manages.

Antinote stores every shortcut in one `keyboardShortcuts` data blob (a JSON
array with per-entry ids), so it can't be a plain value in the defaults TOML
without churning. This patches only the fields listed in WANT and leaves the
rest of the blob alone.

Antinote holds the blob in memory and writes it back, so a change needs the
app quit first: quit, write, relaunch (only if it was running), then re-read
after it settles to catch the app or an iCloud prefs pull putting the old
value back. Every apply, silent unless it changes something.

Antinote is sandboxed. macOS App Data protection hides its container from a
process without Full Disk Access, and `defaults` then reads an empty dict, so
from such a process this warns (until it has succeeded once for the current
WANT) and skips.
"""

import json
import os
import plistlib
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

DOMAIN = "com.chabomakers.Antinote"
KEY = "keyboardShortcuts"

# action -> fields to force. An empty `key` disables the shortcut, which is how
# Antinote itself stores a cleared one.
WANT: dict[str, dict[str, Any]] = {
    # Tuna's Combo Mode owns showing Antinote and making notes.
    "globalShowApp": {"key": ""},
    "hideShowMainWindow": {"key": ""},
}

HOME = Path(os.environ["HOME"])
CONTAINER = HOME / "Library/Containers" / DOMAIN
STAMP = HOME / ".local/state/dotfiles/defaults/.applied/antinote-shortcuts.json"
SETTLE = float(os.environ.get("ANTINOTE_SETTLE_SECONDS", "4"))
QUIT_TIMEOUT = float(os.environ.get("ANTINOTE_QUIT_TIMEOUT", "15"))


def say(msg: str) -> None:
    print(f"antinote: {msg}")


def fail(msg: str) -> None:
    print(f"antinote: {msg}", file=sys.stderr)
    sys.exit(1)


def blocked() -> bool:
    try:
        os.listdir(CONTAINER / "Data/Library/Preferences")
    except PermissionError:
        return True
    except OSError:
        pass
    return False


def read_prefs() -> dict[str, Any]:
    r = subprocess.run(["defaults", "export", DOMAIN, "-"], capture_output=True, check=True)
    return plistlib.loads(r.stdout)


def read_shortcuts(prefs: dict[str, Any]) -> list[dict[str, Any]] | None:
    blob = prefs.get(KEY)
    return None if blob is None else json.loads(blob)


def write_shortcuts(shortcuts: list[dict[str, Any]]) -> None:
    blob = json.dumps(shortcuts, separators=(",", ":"), ensure_ascii=False).encode()
    subprocess.run(["defaults", "write", DOMAIN, KEY, "-data", blob.hex()], check=True)


def drift(shortcuts: list[dict[str, Any]]) -> list[str]:
    """Actions in WANT whose entry doesn't match. A missing action is skipped:
    there is nothing to patch, and Antinote adds it with its default later."""
    return [
        s["action"]
        for s in shortcuts
        if s.get("action") in WANT
        and any(s.get(k) != v for k, v in WANT[s["action"]].items())
    ]


def patch(shortcuts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{**s, **WANT[s["action"]]} if s.get("action") in WANT else s for s in shortcuts]


def running() -> bool:
    return subprocess.run(["pgrep", "-x", "Antinote"], capture_output=True).returncode == 0


def quit_app() -> None:
    subprocess.run(
        ["osascript", "-e", f'tell application id "{DOMAIN}" to quit'],
        capture_output=True,
    )
    deadline = time.monotonic() + QUIT_TIMEOUT
    while running():
        if time.monotonic() >= deadline:
            fail(f"Antinote didn't quit within {QUIT_TIMEOUT:.0f}s; shortcuts left unchanged")
        time.sleep(0.25)


def stamped() -> bool:
    try:
        return json.loads(STAMP.read_text()) == WANT
    except (OSError, ValueError):
        return False


def stamp() -> None:
    STAMP.parent.mkdir(parents=True, exist_ok=True)
    STAMP.write_text(json.dumps(WANT, indent=2, sort_keys=True) + "\n")


def main() -> None:
    if not CONTAINER.exists():
        return  # not installed, or never launched: no prefs to patch
    if blocked():
        if not stamped():
            print(
                "antinote: shortcuts skipped, its container is blocked by macOS App Data "
                "protection; apply from a terminal with Full Disk Access (e.g. Rex)",
                file=sys.stderr,
            )
        return

    prefs = read_prefs()
    shortcuts = read_shortcuts(prefs)
    if shortcuts is None:
        return  # Antinote hasn't saved shortcuts yet; it writes defaults on first change
    stale = drift(shortcuts)
    if not stale:
        if not stamped():
            stamp()
        return

    was_running = running()
    if was_running:
        quit_app()
    write_shortcuts(patch(shortcuts))
    if was_running:
        subprocess.run(["open", "-g", "-b", DOMAIN], check=True)
        time.sleep(SETTLE)

    still = drift(read_shortcuts(read_prefs()) or [])
    if still:
        fail(
            f"{', '.join(still)} reverted after writing; Antinote or its iCloud prefs "
            "sync put the old value back"
        )
    stamp()
    say(f"set {', '.join(stale)}")
    if was_running and prefs.get("appIconPreference") == "trueMenuApp":
        # In Traditional Menu Bar mode a relaunched Antinote ignores URL and
        # hotkey shows until its popover has been opened once by hand. Pseudo
        # Menu Bar ("menuOnly") shows its window straight away.
        say("relaunched; click its menu bar icon once before Tuna's leader = / + work")


if __name__ == "__main__":
    main()
