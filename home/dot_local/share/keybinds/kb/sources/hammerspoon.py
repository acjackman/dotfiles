"""Hammerspoon hotkeys, modals and annotated event taps."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .. import annotations, chords, luaharness
from ..model import Coverage, Row, When

TARGET = ".config/hammerspoon/init.lua"
APP = "Hammerspoon"


def collect(home: Path, repo: Path | None = None) -> tuple[list[Row], list[Coverage]]:
    path = home / TARGET
    label = f"~/{TARGET}"
    if not path.is_file():
        return [], [Coverage(APP, "unavailable", f"{label} not found")]
    text = path.read_text()
    try:
        anns = annotations.parse(text)
        records = luaharness.run("hammerspoon", path)
    except luaharness.LuaUnavailable as e:
        return [], [Coverage(APP, "unavailable", str(e))]
    except (RuntimeError, ValueError) as e:
        return [], [Coverage(APP, "unavailable", str(e))]
    rows, notes = build_rows(records, anns, text, label)
    status = "partial" if notes else "scanned"
    return rows, [Coverage(APP, status, "; ".join(notes) or label, len(rows))]


def build_rows(
    records: list[dict[str, Any]],
    anns: list[annotations.Annotation],
    text: str,
    label: str,
) -> tuple[list[Row], list[str]]:
    modal_names = {r["id"]: r.get("name") or f"modal@{r['line']}" for r in records if r["type"] == "modal"}
    hotkeys = [r for r in records if r["type"] == "hotkey"]
    by_line: dict[int, When] = {}
    for a in anns:
        if a.chord is None and a.target is not None:
            by_line[a.target] = by_line.get(a.target, When()).merged(a.when)
    ann_action = {a.target: a.action for a in anns if a.chord is None and a.action}

    for hk in hotkeys:
        hk["chord"] = " ".join(
            chords.chord(s.get("mods", []), s["key"]) for s in [hk, *(hk.get("seq") or [])]
        )
        hk["when"] = by_line.get(hk.get("line") or -1, When())

    # How each modal is entered: held (press enters, release exits) beats a
    # sequence (press enters, mode waits for the next key).
    entries: dict[int, tuple[dict[str, Any], bool]] = {}
    for hk in hotkeys:
        if hk.get("modal"):
            continue
        for eff in hk.get("pressed") or []:
            if eff.get("t") != "enter":
                continue
            mid = eff["modal"]
            held = any(e.get("t") == "exit" and e.get("modal") == mid for e in hk.get("released") or [])
            if mid not in entries or (held and not entries[mid][1]):
                entries[mid] = (hk, held)

    rows: list[Row] = []
    for hk in hotkeys:
        line = hk.get("line")
        when = hk["when"]
        chord = hk["chord"]
        enabled = bool(hk.get("enabled"))
        if hk.get("modal"):
            entry = entries.get(hk["modal"])
            if entry is None:
                continue  # unreachable modal
            ehk, held = entry
            chord = f"{ehk['chord']}+{chord}" if held else f"{ehk['chord']} {chord}"
            when = ehk["when"].merged(when)
            when.mode = None
            enabled = bool(ehk.get("enabled")) or ehk["when"] != When()
        elif when != When():
            # A context from an annotation means a watcher enables it there.
            enabled = True
        kind, action, to_chord = describe(hk, modal_names)
        if hk.get("group"):
            kind = "prefix"
        # RecursiveBinder and bindHotkeys give a name; keep what the callback did too.
        if name := hk.get("label"):
            action = name if hk.get("group") or not action else f"{name} ({action})"
        action = ann_action.get(line) or action or annotations.preceding_comment(text, line or 0)
        action = action or hk.get("message") or "lua callback"
        rows.append(
            Row(
                layer="global",
                app=APP,
                chord=chord,
                action=action,
                kind=kind,
                to_chord=to_chord,
                when=when,
                source=f"{label}:{line}",
                enabled=enabled,
            )
        )

    notes: list[str] = []
    standalone_targets = set()
    for a in anns:
        if a.chord is None:
            continue
        standalone_targets.add(a.target)
        rows.append(
            Row(
                layer="global",
                app=APP,
                chord=chords.parse_chord(a.chord),
                action=a.action or annotations.preceding_comment(text, a.line) or "annotated binding",
                when=a.when,
                source=f"{label}:{a.line}",
            )
        )
    for r in records:
        if r["type"] != "external":
            continue
        if r["kind"] == "eventtap" and r.get("line") not in standalone_targets:
            notes.append(f"unread event tap at line {r.get('line')} (add a -- keybind: annotation)")
        elif r["kind"] == "spoon" and not r.get("found"):
            notes.append(f"spoon {r['name']} not found")
        elif r["kind"] == "spoon" and r.get("binds") and not r.get("bound"):
            notes.append(f"spoon {r['name']} binds keys itself (not read)")
    return rows, notes


def describe(hk: dict[str, Any], modal_names: dict[int, str]) -> tuple[str, str | None, str | None]:
    """(kind, action, to_chord) from what the hotkey's callbacks did."""
    pressed = hk.get("pressed") or []
    released = hk.get("released") or []
    effects = pressed + released
    for e in pressed:
        if e.get("t") == "enter":
            name = modal_names.get(e["modal"], "modal")
            tap = any(x.get("t") == "keystroke" for x in released)
            suffix = ", tap: escape" if tap else ""
            return "prefix", f"enter {name} mode{suffix}", None
    for e in effects:
        t = e.get("t")
        if t == "keystroke":
            to = chords.chord(e.get("mods", []), e["key"])
            return "remap", f"send {chords.display(to)}", to
        if t == "launch":
            return "bind", f"launch {e.get('app')}", None
        if t == "exec":
            return "bind", f"run {e.get('cmd')}", None
    for e in effects:
        if e.get("t") == "exit":
            return "bind", f"exit {modal_names.get(e['modal'], 'modal')} mode", None
    calls = [e for e in effects if e.get("t") == "call"]
    if len(calls) == 1:
        return "bind", calls[0]["path"], None
    return "bind", None, None
