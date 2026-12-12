"""Rex: ``rex.bind`` calls in init.lua, plus Settings > Keyboard overrides."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .. import annotations, chords, luaharness
from ..model import Coverage, Row, When

INIT = ".config/rex/init.lua"
SHORTCUTS = "Library/Application Support/com.superlogical.rex/Shortcuts/shortcuts.json"
APP = "Rex"
BUNDLE = "com.superlogical.rex"


def parse_keys(keys: str, modes: set[str]) -> tuple[str | None, str]:
    """``resize/left`` -> ("resize", "left"); ``ctrl+space>x`` -> (None, "ctrl+space x")."""
    mode = None
    head, sep, rest = keys.partition("/")
    if sep and head in modes:
        mode, keys = head, rest
    return mode, chords.parse_sequence(keys, sep=">")


def collect(home: Path, repo: Path | None = None) -> tuple[list[Row], list[Coverage]]:
    rows: list[Row] = []
    coverage: list[Coverage] = []
    init = home / INIT
    if not init.is_file():
        coverage.append(Coverage(APP, "unavailable", f"~/{INIT} not found"))
    else:
        try:
            text = init.read_text()
            anns = annotations.parse(text)
            records = luaharness.run("rex", init)
        except luaharness.LuaUnavailable as e:
            coverage.append(Coverage(APP, "unavailable", str(e)))
        except (RuntimeError, ValueError) as e:
            coverage.append(Coverage(APP, "unavailable", str(e)))
        else:
            r, notes = build_rows(records, anns, text)
            rows.extend(r)
            status = "partial" if notes else "scanned"
            coverage.append(Coverage(APP, status, "; ".join(notes) or f"~/{INIT}", len(r)))

    sc = home / SHORTCUTS
    if sc.is_file():
        r = shortcut_rows(json.loads(sc.read_text()))
        rows.extend(r)
        coverage.append(Coverage(f"{APP} settings", "scanned", "Shortcuts/shortcuts.json", len(r)))
    return rows, coverage


def build_rows(
    records: list[dict[str, Any]], anns: list[annotations.Annotation], text: str
) -> tuple[list[Row], list[str]]:
    modes = {r["name"] for r in records if r["type"] == "mode"}
    titles = {r["name"]: r.get("title") for r in records if r["type"] == "action" and r.get("name")}
    ann_when: dict[int, When] = {}
    ann_action: dict[int, str] = {}
    for a in anns:
        if a.chord is None and a.target is not None:
            ann_when[a.target] = ann_when.get(a.target, When()).merged(a.when)
            if a.action:
                ann_action[a.target] = a.action

    rows: list[Row] = []
    for b in records:
        if b["type"] != "bind":
            continue
        line = b.get("line")
        mode, chord = parse_keys(b["keys"], modes)
        when = When(app_in=[BUNDLE], mode=mode).merged(ann_when.get(line or -1, When()))
        if b.get("callback"):
            action = ann_action.get(line) or annotations.preceding_comment(text, line or 0) or "lua callback"
        else:
            action = titles.get(b["action"]) or b["action"]
            args = b.get("args") or {}
            if args:
                action += " " + " ".join(f"{k}={v}" for k, v in sorted(args.items()))
        src = b.get("file") or f"~/{INIT}:{line}"
        rows.append(Row(layer="terminal", app=APP, chord=chord, action=action, when=when, source=src))
    for a in anns:
        if a.chord is not None:
            rows.append(
                Row(
                    layer="terminal",
                    app=APP,
                    chord=chords.parse_sequence(a.chord, sep=">"),
                    action=a.action or "annotated binding",
                    when=When(app_in=[BUNDLE]).merged(a.when),
                    source=f"~/{INIT}:{a.line}",
                )
            )
    rows.sort(key=lambda r: (int(r.source.rsplit(":", 1)[1]), r.chord))
    notes = [
        f"{r['kind']} {r['name']} (line {r.get('line')}) " + ("failed: " + r["error"][:80] if r.get("error") else "not found")
        for r in records
        if r["type"] == "external"
    ]
    return rows, notes


def shortcut_rows(data: dict[str, Any]) -> list[Row]:
    layer = data.get("layer") or {}
    src = f"~/{SHORTCUTS}"
    rows = []
    for b in layer.get("bindings") or []:
        for k in b.get("keys") or []:
            rows.append(
                Row("terminal", APP, chords.parse_sequence(k, sep=">"), b.get("action", "?"),
                    when=When(app_in=[BUNDLE]), source=src)
            )  # fmt: skip
    for b in layer.get("removals") or []:
        for k in b.get("keys") or []:
            rows.append(
                Row("terminal", APP, chords.parse_sequence(k, sep=">"), f"removed: {b.get('action', '?')}",
                    kind="unbind", when=When(app_in=[BUNDLE]), source=src)
            )  # fmt: skip
    return rows
