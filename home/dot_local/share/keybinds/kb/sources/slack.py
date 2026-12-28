"""Slack's global shortcut for Slackbot Mini, read live from its logs.

The shortcut is a Slack account pref (``cmdShiftO``, ``ctrlCtrl`` or
``none``) with no local copy, so it can't be set from here. The web app logs
it on each boot ("[SLACKBOTMINI:SHORTCUT] Syncing OS shortcuts {...}"); the
newest such line in its console logs is what Slack registered. ``cmdShiftO``
is a global cmd+shift+o (fixed in Slack's code); ``ctrlCtrl`` is a
double-press of Control, which isn't a chord, so it is noted under coverage.
The Slack settings hook at the repo root warns on apply when either is on.

Slack also grabs a global shift+cmd+space (``toggle_mute``) while you're in a
huddle, but only when the account pref ``huddles_global_mute`` is on (Slack
preferences, Audio & video). Nothing local records that pref, so it is only a
coverage note, shown whenever Slack is installed.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from .. import chords
from ..model import Coverage, Row

LOGS = "Library/Application Support/Slack/logs/default"
COVERAGE = "Slack"
LIVE = True
APP = "Slack"
HUDDLE = Coverage(
    "Slack huddle mute", "unsupported",
    "shift+cmd+space while in a huddle, if the account pref huddles_global_mute is on: not readable, check Slack's Audio & video prefs",
)
LINE = re.compile(r"\[SLACKBOTMINI:SHORTCUT\] Syncing OS shortcuts (\{.*\})")


def shortcut_pref(logs: Path) -> tuple[str, Path] | None:
    """The newest logged pref and the log it came from."""
    files = sorted(logs.glob("webapp-console*.log"), key=lambda p: p.stat().st_mtime, reverse=True)
    for log in files:
        try:
            text = log.read_text(errors="replace")
        except OSError:
            continue
        found = None
        for m in LINE.finditer(text):
            try:
                found = json.loads(m.group(1)).get("shortcutPref")
            except ValueError:
                continue
        if found is not None:
            return str(found), log
    return None


def collect(home: Path, repo: Path | None = None) -> tuple[list[Row], list[Coverage]]:
    logs = home / LOGS
    if not logs.is_dir():
        return [], [Coverage(COVERAGE, "unavailable", f"~/{LOGS} not found")]
    rows, coverage = _slackbot_mini(home, logs)
    return rows, [*coverage, HUDDLE]


def _slackbot_mini(home: Path, logs: Path) -> tuple[list[Row], list[Coverage]]:
    got = shortcut_pref(logs)
    if got is None:
        return [], [Coverage(COVERAGE, "partial", "no Slackbot Mini shortcut line in the web app logs yet")]
    pref, log = got
    where = f"~/{log.relative_to(home)}"
    if pref == "cmdShiftO":
        row = Row("global", APP, chords.chord(["cmd", "shift"], "o"), "open Slackbot Mini",
                  source=where, managed=False)
        return [row], [Coverage(COVERAGE, "scanned", f"Slackbot Mini shortcut from {where}", 1)]
    if pref == "ctrlCtrl":
        return [], [Coverage(COVERAGE, "partial", "Slackbot Mini is on double-press Control (not a chord, not checked)")]
    return [], [Coverage(COVERAGE, "scanned", f"Slackbot Mini shortcut {pref}", 0)]
