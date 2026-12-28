#!/usr/bin/env python3
"""Warn when Slack settings chezmoi can't set have drifted.

Report-only: prints what to change in Slack and exits 0, so it never quits
Slack or fails an apply. Silent when everything matches or Slack isn't set up.

Both settings belong to the Slack account, not to this machine, so writing a
local file doesn't hold:

- Menu bar icon. Slack's state file (storage/root-state.json) keeps it at
  `settings.darwin.showMacMenuBarIcon`, the value Slack resolves from its
  layers (slackDefaults < itDefaults < userChoices < itPolicy). But on every
  launch the web app pushes its own value from the account's prefs, so a
  value written while Slack is quit is put back about 8 seconds after launch.
  The file does show what Slack is using right now, so it is a reliable check.
  Missing means on: Slack's default is to show it.
- Slackbot Mini shortcut (`cmdShiftO`: a global cmd+shift+O, `ctrlCtrl`:
  double-press Control, `none`). This is an account pref with no local copy.
  The web app logs it on each boot ("[SLACKBOTMINI:SHORTCUT] Syncing OS
  shortcuts {... "shortcutPref": ...}"), so the newest such line in its
  console logs is what this reads. With no such line it says nothing.
"""

import json
import os
import re
import sys
from pathlib import Path
from typing import Any

HOME = Path(os.environ["HOME"])
SLACK = HOME / "Library/Application Support/Slack"
STATE = SLACK / "storage/root-state.json"
LOGS = SLACK / "logs/default"

SHORTCUT_LINE = re.compile(r"\[SLACKBOTMINI:SHORTCUT\] Syncing OS shortcuts (\{.*\})")
SHORTCUTS = {"cmdShiftO": "cmd+shift+O (global)", "ctrlCtrl": "double-press Control"}


def menu_bar_icon() -> bool | None:
    """Whether Slack shows its menu bar icon; None when there's no state yet."""
    try:
        settings = json.loads(STATE.read_text()).get("settings")
    except (OSError, ValueError):
        return None
    if not isinstance(settings, dict):
        return None
    darwin = settings.get("darwin")
    return not (isinstance(darwin, dict) and darwin.get("showMacMenuBarIcon") is False)


def slackbot_shortcut() -> str | None:
    """The Slackbot Mini shortcut pref from the newest log line, or None."""
    logs = sorted(LOGS.glob("webapp-console*.log"), key=lambda p: p.stat().st_mtime, reverse=True)
    for log in logs:
        try:
            text = log.read_text(errors="replace")
        except OSError:
            continue
        found: Any = None
        for m in SHORTCUT_LINE.finditer(text):
            try:
                found = json.loads(m.group(1)).get("shortcutPref")
            except ValueError:
                continue
        if found is not None:
            return str(found)
    return None


def main() -> None:
    if not SLACK.is_dir():
        return
    problems = []
    if menu_bar_icon():
        problems.append(
            "menu bar icon is on: uncheck \"Show Slack in menu bar\" "
            "(Slack settings, or right-click the icon)"
        )
    pref = slackbot_shortcut()
    if pref not in (None, "none"):
        problems.append(
            f"Slackbot Mini shortcut is {SHORTCUTS.get(pref, pref)}: "
            "set it to None in Slack's preferences"
        )
    for p in problems:
        print(f"slack: {p}", file=sys.stderr)


if __name__ == "__main__":
    main()
