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


# --- key notations used by terminal tools -----------------------------------

_NAMED = {
    "cr": "return",
    "enter": "return",
    "return": "return",
    "esc": "escape",
    "escape": "escape",
    "tab": "tab",
    "space": "space",
    "bs": "delete",
    "bspace": "delete",
    "backspace": "delete",
    "del": "forwarddelete",
    "dc": "forwarddelete",
    "delete": "forwarddelete",
    "lt": "<",
    "gt": ">",
    "bar": "|",
    "bslash": "\\",
    "up": "up",
    "down": "down",
    "left": "left",
    "right": "right",
    "home": "home",
    "end": "end",
    "pageup": "pageup",
    "ppage": "pageup",
    "pagedown": "pagedown",
    "npage": "pagedown",
    "insert": "insert",
    "ic": "insert",
    "btab": "shift+tab",
    "s-tab": "shift+tab",
}

_PREFIX_MODS = {"c": "ctrl", "m": "alt", "a": "alt", "s": "shift", "d": "cmd"}


def _named_or_char(key: str) -> str:
    if key == " ":
        return "space"
    low = key.lower()
    if low in _NAMED:
        return _NAMED[low]
    if len(low) > 1 and low[0] == "f" and low[1:].isdigit():
        return low
    if len(key) == 1 and key.isalpha() and key.isupper():
        return f"shift+{key.lower()}"
    return norm_key(key)


def _with_mods(mods: list[str], key: str) -> str:
    """Join mods onto a key that may already carry shift (``K`` → ``shift+k``)."""
    *extra, k = key.split("+") if key not in ("+",) else ["+"]
    return chord([*mods, *extra], k)


def dash_chord(token: str) -> str | None:
    """``C-M-x`` style (tmux, vim inner part); None if not that shape."""
    parts = token.split("-")
    if token.endswith("--"):
        parts = [*token[:-2].split("-"), "-"]
    if len(parts) < 2 or not parts[-1]:
        return None
    mods = parts[:-1]
    if not all(m.lower() in _PREFIX_MODS for m in mods):
        return None
    key = parts[-1]
    # In C-x the case of x doesn't add shift; S- does that explicitly.
    base = _NAMED.get(key.lower(), key.lower() if len(key) == 1 else norm_key(key))
    return _with_mods([_PREFIX_MODS[m.lower()] for m in mods], base)


def tmux_key(token: str) -> str:
    c = dash_chord(token)
    if c and token[-1].isupper() and token[-2] == "-":
        c = _with_mods(["shift"], c)  # tmux's C-R is ctrl+shift+r, unlike vim's
    return c or _named_or_char(token)


def vim_keys(text: str, leader: str = "space", localleader: str = "\\") -> str:
    """Vim key notation (``<leader>f<C-x>K``) to a canonical sequence."""
    out: list[str] = []
    i = 0
    while i < len(text):
        if text[i] == "<":
            j = text.find(">", i + 2)
            if j > 0:
                tok = text[i + 1 : j]
                low = tok.lower()
                done = None
                if low == "leader":
                    done = _named_or_char(leader)
                elif low == "localleader":
                    done = _named_or_char(localleader)
                elif (c := dash_chord(tok)) is not None:
                    done = c
                elif low in _NAMED or (low[0] == "f" and low[1:].isdigit()):
                    done = _named_or_char(tok)
                if done is not None:
                    out.append(done)
                    i = j + 1
                    continue
        out.append(_named_or_char(text[i]))
        i += 1
    return " ".join(out)


def caret_keys(text: str) -> str | None:
    """zsh bindkey notation (``^X^E``, ``^[x``, ``\\ex``); None for raw escape sequences."""
    out: list[str] = []
    meta = False
    i = 0
    while i < len(text):
        c = text[i]
        if text.startswith("^[[", i) or text.startswith("\\e[", i) or text.startswith("^[O", i):
            return None
        if text.startswith("^[", i) or text.startswith("\\e", i) or text.startswith("\\M-", i):
            meta = True
            i += 3 if text.startswith("\\M-", i) else 2
            continue
        if c == "^" and i + 1 < len(text):
            n = text[i + 1]
            mods = ["alt"] if meta else []
            out.append(chord(mods, "delete") if n == "?" else chord(["ctrl", *mods], n.lower()))
            i += 2
        else:
            key = "space" if c == " " else c
            out.append(chord(["alt"], key) if meta else _named_or_char(key))
            i += 1
        meta = False
    return " ".join(out) or None
