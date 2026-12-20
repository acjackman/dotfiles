"""Tuna: global hotkeys plus the combo-mode tree.

Combo mode opens on its hotkey and walks a tree of single keys, so each leaf
comes out as a sequence: ``cmd+space t n``.
"""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

from .. import chords, decoders
from ..model import Coverage, Row

TARGET = ".config/tuna/config.toml"
APP = "Tuna"


def collect(home: Path, repo: Path | None = None) -> tuple[list[Row], list[Coverage]]:
    path = home / TARGET
    if not path.is_file():
        return [], [Coverage(APP, "unavailable", f"~/{TARGET} not found")]
    try:
        data = tomllib.loads(path.read_text())
    except tomllib.TOMLDecodeError as e:
        return [], [Coverage(APP, "unavailable", f"cannot parse: {e}")]
    rows = build_rows(data, f"~/{TARGET}")
    return rows, [Coverage(APP, "scanned", f"~/{TARGET}", len(rows))]


def _hotkey(spec: dict[str, Any] | None) -> str | None:
    if not spec or "carbonKeyCode" not in spec:
        return None
    return decoders.carbon_chord(int(spec["carbonKeyCode"]), int(spec.get("carbonModifiers", 0)))


def _command_text(cmd: dict[str, Any]) -> str:
    action = str(cmd.get("actionIdentifier", "")).rsplit("/", 1)[-1]
    subjects = cmd.get("subjectIdentifiers") or []
    subject = str(subjects[0]) if subjects else ""
    subject = subject.removeprefix("text:")
    if subject.startswith("tuna.applications/"):
        subject = Path(subject.removeprefix("tuna.applications/")).stem
    else:
        subject = subject.rsplit("/", 1)[-1] if subject.startswith("tuna.") else subject
    return f"{action} {subject}".strip()


def build_rows(data: dict[str, Any], label: str) -> list[Row]:
    rows: list[Row] = []
    app = (data.get("hotkeys") or {}).get("app") or {}
    if ch := _hotkey(app.get("activate")):
        rows.append(Row("global", APP, ch, "open Tuna", source=label))
    combo = _hotkey(app.get("comboMode"))
    if combo:
        rows.append(Row("global", APP, combo, "enter combo mode", kind="prefix", source=label))
    for custom in (data.get("hotkeys") or {}).get("custom") or []:
        if ch := _hotkey(custom.get("shortcut")):
            rows.append(Row("global", APP, ch, _command_text(custom.get("command") or {}), source=label))

    def walk(bindings: list[dict[str, Any]], prefix: str) -> None:
        for b in bindings:
            k = b.get("key")
            if not k:
                continue
            k = str(k)
            # Tuna keys are case-sensitive: 'Z' is shift+z, distinct from 'z'.
            step = f"shift+{k.lower()}" if len(k) == 1 and k.isalpha() and k.isupper() else chords.norm_key(k)
            chord = f"{prefix} {step}"
            dest = b.get("destination") or {}
            if dest.get("type") == "group":
                walk(dest.get("bindings") or [], chord)
                continue
            action = b.get("label") or _command_text(dest.get("command") or {})
            rows.append(Row("global", APP, chord, action, source=label))

    if combo:
        walk((data.get("comboMode") or {}).get("bindings") or [], combo)
    return rows
