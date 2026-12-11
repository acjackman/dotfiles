"""VS Code-style ``keybindings.json``: VS Code, Cursor and T3 Code.

Each entry is ``{key, command, when}``; a ``-command`` entry removes a
default. ``when`` clauses become expressions, so overlaps they gate come out
as possible, not confirmed. T3 Code's file isn't managed by chezmoi.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import NamedTuple

from .. import chords, jsonc
from ..model import Coverage, Row, When


class App(NamedTuple):
    name: str
    target: str
    bundle: str
    managed: bool = True


APPS = (
    App("VS Code", "Library/Application Support/Code/User/keybindings.json", "com.microsoft.VSCode"),
    App("Cursor", "Library/Application Support/Cursor/User/keybindings.json", "com.todesktop.230313mzl4w4u92"),
    App("T3 Code", ".t3/userdata/keybindings.json", "com.t3tools.t3code", managed=False),
)


def _mac_only(expr: str | None) -> tuple[bool, str | None]:
    """Resolve T3's ``isMac`` terms for this platform: (enabled, rest)."""
    if not expr or "isMac" not in expr:
        return True, expr
    terms = [t.strip() for t in expr.split("&&")]
    if "!isMac" in terms:
        return False, expr
    rest = " && ".join(t for t in terms if t != "isMac")
    return True, rest or None


def rows_for(app: App, text: str, label: str) -> list[Row]:
    rows = []
    for e in jsonc.loads(text):
        key, command = e.get("key"), str(e.get("command", ""))
        if not key or not command:
            continue
        enabled, expr = _mac_only(e.get("when"))
        removed = command.startswith("-")
        action = command[1:] if removed else command
        if "args" in e:
            action += " " + json.dumps(e["args"], separators=(",", ":"))[:60]
        chord = chords.parse_sequence(re.sub(r"\s+", " ", key.strip()))
        rows.append(Row(
            "app", app.name, chord, f"removed: {action}" if removed else action,
            kind="unbind" if removed else "bind",
            when=When(app_in=[app.bundle], expr=expr),
            source=label, managed=app.managed, enabled=enabled,
        ))
    return rows


def collect(home: Path, repo: Path | None = None) -> tuple[list[Row], list[Coverage]]:
    rows: list[Row] = []
    cov: list[Coverage] = []
    for app in APPS:
        path = home / app.target
        label = f"~/{app.target}"
        if not path.is_file():
            note = "" if app.managed else " (not managed by chezmoi)"
            cov.append(Coverage(app.name, "unavailable", f"{label} not found{note}"))
            continue
        try:
            r = rows_for(app, path.read_text(), label)
        except (ValueError, AttributeError) as e:
            cov.append(Coverage(app.name, "unavailable", f"cannot parse: {e}"))
            continue
        rows.extend(r)
        cov.append(Coverage(app.name, "scanned", label + ("" if app.managed else " (live, not managed)"), len(r)))
    return rows, cov
