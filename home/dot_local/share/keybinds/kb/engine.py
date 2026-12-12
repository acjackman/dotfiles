"""Conflict detection.

Two bindings conflict when they're both enabled, bind the same chord to
different actions, and their contexts overlap (apps, foreground process,
mode, extras). A binding also conflicts with a sequence it starts, since one
of the two can never fire (prefix ambiguity). Overlap that depends on an
opaque condition (VS Code's ``when``) is only "possible".
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations

from .model import Row, When


@dataclass
class Conflict:
    chord: str
    a: Row
    b: Row
    status: str  # confirmed | possible | intended
    reason: str = ""  # why intended, or what kind of overlap


@dataclass
class Intended:
    chord: str
    apps: list[str]
    reason: str

    def matches(self, c: Conflict) -> bool:
        if c.chord != self.chord and not c.chord.startswith(self.chord + " "):
            return False
        pair = {c.a.app, c.b.app}
        # An overlap between two apps doesn't excuse a duplicate inside one.
        return not self.apps or (pair <= set(self.apps) and (len(pair) == 2 or len(self.apps) == 1))


def _set_overlap(
    a_in: list[str] | None, a_out: list[str] | None, b_in: list[str] | None, b_out: list[str] | None
) -> bool:
    """Whether two in/not-in constraints over the same universe can both hold."""
    if a_in is not None and b_in is not None:
        candidates = set(a_in) & set(b_in)
    elif a_in is not None:
        candidates = set(a_in)
    elif b_in is not None:
        candidates = set(b_in)
    else:
        return True  # both open-ended; exclusions can't cover everything
    excluded = set(a_out or []) | set(b_out or [])
    return bool(candidates - excluded)


# Apps that wait for the rest of a sequence before acting on a shorter map.
WAITS_FOR_SEQUENCE = {"nvim"}

# A foreground-process condition only holds inside a terminal emulator.
TERMINALS = [
    "com.superlogical.rex",
    "com.mitchellh.ghostty",
    "com.apple.Terminal",
    "com.googlecode.iterm2",
    "org.alacritty",
    "net.kovidgoyal.kitty",
    "com.github.wez.wezterm",
]


def _apps(w: When) -> list[str] | None:
    if w.app_in is None and w.fg_proc_in:
        return TERMINALS
    return w.app_in


def overlap(a: When, b: When) -> str | None:
    """None if disjoint, else "confirmed" or "possible"."""
    if a.mode != b.mode:
        return None
    if not _set_overlap(_apps(a), a.app_not_in, _apps(b), b.app_not_in):
        return None
    if not _set_overlap(a.fg_proc_in, a.fg_proc_not_in, b.fg_proc_in, b.fg_proc_not_in):
        return None
    if a.expr or b.expr:
        return "possible"
    return "confirmed"


def _extras_overlap(a: Row, b: Row) -> bool:
    return not a.extras or not b.extras or bool(set(a.extras) & set(b.extras))


def _remapped_away(remaps: list[Row], live: list[Row]) -> list[Conflict]:
    """Bindings on a key that the remap layer turns into another key everywhere."""
    gone = {r.chord: r for r in remaps if r.to_chord and r.when == When() and "+" not in r.chord}
    out = []
    for r in live:
        first = r.chord.split(" ")[0]
        key = first.rsplit("+", 1)[-1] if not first.endswith("++") else "+"
        if key in gone:
            g = gone[key]
            out.append(Conflict(r.chord, g, r, "confirmed", f"unreachable: {g.action}"))
    return out


def find(rows: list[Row], intended: list[Intended] | None = None) -> list[Conflict]:
    enabled = [r for r in rows if r.enabled and r.kind != "unbind"]
    # The remap layer transforms keys before anything else sees them, so it
    # never collides chord-for-chord; it can only make bindings unreachable.
    remaps = [r for r in enabled if r.layer == "remap"]
    live = [r for r in enabled if r.layer != "remap"]
    out: list[Conflict] = _remapped_away(remaps, live)
    for a, b in combinations(live, 2):
        if not _extras_overlap(a, b):
            continue
        if a.app == b.app and (a.when.expr or b.when.expr):
            continue  # the app resolves its own when-clauses
        prefix_pair = a.chord != b.chord
        if prefix_pair and a.app == b.app and a.app in WAITS_FOR_SEQUENCE:
            continue  # vim waits (timeoutlen) for the longer map: gc/gcc, a/af
        if a.chord == b.chord:
            if a.action == b.action:
                continue
            if a.kind == "prefix" and b.kind == "prefix":
                continue  # two modes on one leader: the sequences decide
            kind = "same chord"
        elif b.chord.startswith(a.chord + " ") and a.kind != "prefix":
            kind = f"{a.chord} also starts a sequence"
        elif a.chord.startswith(b.chord + " ") and b.kind != "prefix":
            kind = f"{b.chord} also starts a sequence"
        else:
            continue
        status = overlap(a.when, b.when)
        if status is None:
            continue
        out.append(Conflict(min(a.chord, b.chord, key=len), a, b, status, kind))
    for c in out:
        for i in intended or []:
            if i.matches(c):
                c.status, c.reason = "intended", i.reason
                break
    out.sort(key=lambda c: ({"confirmed": 0, "possible": 1, "intended": 2}[c.status], c.chord))
    return out
