"""Karabiner-Elements: the remap layer under every other binding.

Reads the compiled ``~/.config/karabiner/karabiner.json`` when it exists
(what Karabiner actually runs), else the goku source ``data/karabiner/karabiner.edn``
in the repo. goku's EDN here is karabiner.json's own schema written as EDN, so
both go through one converter.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .. import chords, edn
from ..model import Coverage, Row, When

TARGET = ".config/karabiner/karabiner.json"
EDN = "data/karabiner/karabiner.edn"
APP = "Karabiner"

KEYS = {
    "grave_accent_and_tilde": "`",
    "hyphen": "-",
    "equal_sign": "=",
    "open_bracket": "[",
    "close_bracket": "]",
    "backslash": "\\",
    "semicolon": ";",
    "quote": "'",
    "comma": ",",
    "period": ".",
    "slash": "/",
    "spacebar": "space",
    "return_or_enter": "return",
    "delete_or_backspace": "delete",
    "delete_forward": "forwarddelete",
    "caps_lock": "capslock",
    "left_arrow": "left",
    "right_arrow": "right",
    "up_arrow": "up",
    "down_arrow": "down",
    "page_up": "pageup",
    "page_down": "pagedown",
}

MODS = {
    "left_shift": "shift",
    "right_shift": "shift",
    "shift": "shift",
    "left_control": "ctrl",
    "right_control": "ctrl",
    "control": "ctrl",
    "left_option": "alt",
    "right_option": "alt",
    "option": "alt",
    "left_command": "cmd",
    "right_command": "cmd",
    "command": "cmd",
    "fn": "fn",
}


def key(name: str) -> str:
    return KEYS.get(name, name)


def _norm(v: Any) -> Any:
    """Dashes to underscores in map keys, goku's `key` to `key_code`."""
    if isinstance(v, dict):
        out = {}
        for k, x in v.items():
            k = str(k).replace("-", "_")
            out["key_code" if k == "key" else k] = _norm(x)
        return out
    if isinstance(v, list):
        return [_norm(x) for x in v]
    return v


def _pairs(v: Any) -> list[tuple[str, str]]:
    """simple_modifications / fn_function_keys as (from, to) in either format."""
    if isinstance(v, dict):  # goku: {caps_lock: f19}
        return [(str(a), str(b)) for a, b in v.items()]
    out = []
    for m in v or []:  # json: [{from: {key_code}, to: [{key_code}]}]
        frm = (m.get("from") or {}).get("key_code")
        to = m.get("to") or []
        to = to[0] if isinstance(to, list) and to else to
        to_name = (to or {}).get("key_code") or (to or {}).get("consumer_key_code") or "?"
        if frm:
            out.append((frm, to_name))
    return out


def load(home: Path, repo: Path | None) -> tuple[dict[str, Any], str] | None:
    """(profile, rules, source label) in one normalized shape."""
    compiled = home / TARGET
    if compiled.is_file():
        data = _norm(json.loads(compiled.read_text()))
        profiles = data.get("profiles") or []
        prof = next((p for p in profiles if p.get("selected")), profiles[0] if profiles else {})
        rules = (prof.get("complex_modifications") or {}).get("rules") or []
        return {
            "simple": _pairs(prof.get("simple_modifications")),
            "fn": _pairs(prof.get("fn_function_keys")),
            "rules": [(r.get("description", ""), m) for r in rules for m in r.get("manipulators") or []],
        }, f"~/{TARGET}"
    if repo and (repo / EDN).is_file():
        data = _norm(edn.loads((repo / EDN).read_text()))
        profiles = data.get("profiles") or {}
        prof = next((p for p in profiles.values() if p.get("default")), next(iter(profiles.values()), {}))
        return {
            "simple": _pairs(prof.get("simple_modifications")),
            "fn": _pairs(prof.get("fn_function_keys")),
            "rules": [(r.get("des", ""), m) for r in data.get("main") or [] for m in r.get("rules") or []],
        }, EDN
    return None


def collect(home: Path, repo: Path | None = None) -> tuple[list[Row], list[Coverage]]:
    try:
        loaded = load(home, repo)
    except (ValueError, KeyError, TypeError) as e:
        return [], [Coverage(APP, "unavailable", f"cannot parse: {e}")]
    if loaded is None:
        return [], [Coverage(APP, "unavailable", f"~/{TARGET} not found and no repo to read {EDN} from")]
    data, label = loaded
    rows = build_rows(data, label)
    return rows, [Coverage(APP, "scanned", label, len(rows))]


def _bundles(cond: dict[str, Any]) -> list[str]:
    out = []
    for b in cond.get("bundle_identifiers") or []:
        out.append(re.sub(r"\\(.)", r"\1", b.strip("^$")))
    return out


def _to_text(events: list[dict[str, Any]]) -> str:
    parts = []
    for e in events:
        if "key_code" in e:
            mods = [MODS.get(m, m) for m in e.get("modifiers") or []]
            parts.append(chords.display(chords.chord(mods, key(e["key_code"]))))
        elif "set_variable" in e:
            continue
        else:
            parts.append(next(iter(e), "?"))
    return ", ".join(parts)


def build_rows(data: dict[str, Any], label: str) -> list[Row]:
    rows: list[Row] = []
    for frm, to in data["simple"]:
        rows.append(
            Row("remap", APP, key(frm), f"{key(frm)} → {key(to)}", kind="remap", to_chord=key(to), source=label)
        )
    for frm, to in data["fn"]:
        rows.append(Row("remap", APP, key(frm), f"{frm} → {to}", kind="remap", source=label))
    for desc, m in data["rules"]:
        frm = m.get("from") or {}
        if "simultaneous" in frm:
            chord = "&".join(key(k.get("key_code", "?")) for k in frm["simultaneous"])
        elif "key_code" in frm:
            mods = (frm.get("modifiers") or {}).get("mandatory") or []
            chord = chords.chord([MODS.get(x, x) for x in mods], key(frm["key_code"]))
        else:
            continue
        when = When()
        for c in m.get("conditions") or []:
            if c.get("type") == "frontmost_application_unless":
                when.app_not_in = _bundles(c)
            elif c.get("type") == "frontmost_application_if":
                when.app_in = _bundles(c)
        if m.get("to_if_held_down"):
            action = f"hold: {_to_text(m['to_if_held_down'])}"
        elif m.get("to"):
            action = f"send {_to_text(m['to'])}"
        else:
            action = desc or "rule"
        rows.append(Row("remap", APP, chord, action, kind="remap", when=when, source=label))
    return rows
