"""``-- keybind:`` annotations in Lua configs.

Some bindings can't be read from the code: a callback decides at run time
(Rex's ``is_vim``), a watcher enables a hotkey per app, or an event tap
grabs a key without any hotkey call. An annotation states what the code
can't show::

    -- keybind: app_in=com.chabomakers.Antinote
    -- keybind: cmd+shift+n app_in=com.mitchellh.ghostty action="new window"

Without a chord, it applies to the bindings registered on the next code
line. With a chord, it's a binding of its own. Keys: ``app_in``,
``app_not_in``, ``fg_proc_in``, ``fg_proc_not_in`` (comma lists), ``mode``,
``action``.
"""

from __future__ import annotations

import re
import shlex
from dataclasses import dataclass, field

from .model import When

PATTERN = re.compile(r"^\s*--\s*keybind:\s*(.*)$")
LIST_KEYS = ("app_in", "app_not_in", "fg_proc_in", "fg_proc_not_in")


@dataclass
class Annotation:
    line: int  # line of the annotation itself
    target: int | None  # next code line, for chordless annotations
    chord: str | None = None
    when: When = field(default_factory=When)
    action: str | None = None


def parse(text: str) -> list[Annotation]:
    lines = text.splitlines()
    out: list[Annotation] = []
    for i, raw in enumerate(lines, start=1):
        m = PATTERN.match(raw)
        if not m:
            continue
        ann = Annotation(line=i, target=_next_code_line(lines, i))
        for tok in shlex.split(m.group(1)):
            if "=" not in tok:
                if ann.chord is not None:
                    raise ValueError(f"line {i}: two chords in one annotation")
                ann.chord = tok
                continue
            key, value = tok.split("=", 1)
            if key in LIST_KEYS:
                setattr(ann.when, key, [v for v in value.split(",") if v])
            elif key == "mode":
                ann.when.mode = value
            elif key == "action":
                ann.action = value
            else:
                raise ValueError(f"line {i}: unknown annotation key {key!r}")
        out.append(ann)
    return out


def _next_code_line(lines: list[str], after: int) -> int | None:
    for j in range(after, len(lines)):
        stripped = lines[j].strip()
        if stripped and not stripped.startswith("--"):
            return j + 1
    return None


def preceding_comment(text: str, line: int) -> str | None:
    """First sentence of the comment block directly above ``line``."""
    lines = text.splitlines()
    block: list[str] = []
    j = line - 2
    while j >= 0 and lines[j].strip().startswith("--"):
        body = lines[j].strip().lstrip("-").strip()
        if not PATTERN.match(lines[j]):
            block.insert(0, body)
        j -= 1
    joined = " ".join(b for b in block if b)
    if not joined:
        return None
    return re.split(r"(?<=[.!?])\s", joined, maxsplit=1)[0].rstrip(".")
