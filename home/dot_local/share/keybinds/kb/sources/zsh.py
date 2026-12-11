"""zsh: ``bindkey`` and ``zvm_bindkey`` lines in the deployed zsh config."""

from __future__ import annotations

import re
import shlex
from pathlib import Path

from .. import chords
from ..model import Coverage, Row, When

DIR = ".config/zsh"
APP = "zsh"
KEYMAPS = {"main", "emacs", "viins", "vicmd", "visual", "viopp", "isearch", "command", "menuselect"}
_LINE = re.compile(r"^\s*(?:zvm_)?bindkey\s")


def collect(home: Path, repo: Path | None = None) -> tuple[list[Row], list[Coverage]]:
    root = home / DIR
    files = sorted(p for p in root.rglob("*.zsh") if p.is_file()) if root.is_dir() else []
    if not files:
        return [], [Coverage(APP, "unavailable", f"~/{DIR}/*.zsh not found")]
    rows: list[Row] = []
    skipped = 0
    for path in files:
        label = f"~/{path.relative_to(home)}"
        for n, line in enumerate(path.read_text().splitlines(), 1):
            if not _LINE.match(line):
                continue
            try:
                words = shlex.split(line, comments=True)
            except ValueError:
                continue
            zvm = words[0] == "zvm_bindkey"
            args, keymap, typed = words[1:], None, False
            if zvm and args:
                keymap, args = args[0], args[1:]
            while args and args[0].startswith("-"):
                flag = args.pop(0)
                if flag == "-M" and args:
                    keymap = args.pop(0)
                elif flag == "-s":
                    typed = True
            if len(args) < 2:
                continue  # bindkey -v, listings
            chord = chords.caret_keys(args[0])
            if chord is None:
                skipped += 1
                continue
            action = f"type {args[1]!r}" if typed else args[1]
            mode = keymap if keymap in KEYMAPS - {"main", "emacs"} else None
            rows.append(Row("tui", APP, chord, action, when=When(fg_proc_in=["zsh"], mode=mode), source=f"{label}:{n}"))
    detail = f"~/{DIR}/*.zsh" + (f"; {skipped} raw escape-sequence binds skipped" if skipped else "")
    return rows, [Coverage(APP, "scanned", detail, len(rows))]
