"""Canonical chord notation.

A chord is lowercase modifiers in ⌃⌥⇧⌘ order then the key, joined by "+":
``ctrl+alt+shift+cmd+k``. A sequence is chords joined by spaces:
``ctrl+space x``. A held-mode chord puts the held key first: ``f19+a``.
"""

from __future__ import annotations

from collections.abc import Iterable

MOD_ORDER = ("fn", "ctrl", "alt", "shift", "cmd")

MOD_ALIASES = {
    "fn": "fn",
    "function": "fn",
    "ctrl": "ctrl",
    "control": "ctrl",
    "⌃": "ctrl",
    "^": "ctrl",
    "alt": "alt",
    "opt": "alt",
    "option": "alt",
    "⌥": "alt",
    "shift": "shift",
    "⇧": "shift",
    "cmd": "cmd",
    "command": "cmd",
    "super": "cmd",
    "mod": "cmd",
    "⌘": "cmd",
}

KEY_ALIASES = {
    "enter": "return",
    "ret": "return",
    "cr": "return",
    "esc": "escape",
    "spc": "space",
    " ": "space",
    "backspace": "delete",
    "bs": "delete",
    "del": "forwarddelete",
    "grave": "`",
    "backtick": "`",
    "arrowleft": "left",
    "arrowright": "right",
    "arrowup": "up",
    "arrowdown": "down",
    "pgup": "pageup",
    "pgdn": "pagedown",
}

# Display aliases for common modifier sets.
DISPLAY_ALIASES = {
    "ctrl+alt+shift+cmd": "hyper",
    "ctrl+alt+shift": "meh",
}


def norm_mods(mods: Iterable[str]) -> list[str]:
    """Normalize modifier names and sort them into canonical order."""
    out = set()
    for m in mods:
        name = MOD_ALIASES.get(m.strip().lower())
        if name is None:
            raise ValueError(f"unknown modifier: {m!r}")
        out.add(name)
    return [m for m in MOD_ORDER if m in out]


def norm_key(key: str) -> str:
    k = key.strip()
    if len(k) > 1 or k.isalpha():
        k = k.lower()
    return KEY_ALIASES.get(k, k)


def chord(mods: Iterable[str], key: str) -> str:
    return "+".join([*norm_mods(mods), norm_key(key)])


def parse_chord(text: str) -> str:
    """Normalize a ``mod+mod+key`` string (any modifier order or aliases)."""
    t = text.strip()
    # A trailing "+" is the plus key itself: "cmd++".
    if t.endswith("++"):
        parts = t[:-2].split("+") + ["+"]
    elif t == "+":
        parts = ["+"]
    else:
        parts = t.split("+")
    *mods, key = parts
    return chord(mods, key)


def parse_sequence(text: str, sep: str = " ") -> str:
    return " ".join(parse_chord(p) for p in text.split(sep) if p)


def display(ch: str) -> str:
    """Human display form: swaps full modifier sets for hyper/meh."""
    out = []
    for c in ch.split(" "):
        parts = c.split("+")
        mods, key = parts[:-1], parts[-1]
        joined = "+".join(mods)
        if joined in DISPLAY_ALIASES:
            out.append(f"{DISPLAY_ALIASES[joined]}+{key}")
        else:
            out.append(c)
    return " ".join(out)
