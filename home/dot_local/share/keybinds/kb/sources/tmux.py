"""tmux: ``bind-key``/``unbind-key`` and the prefix, following ``source-file``.

Prefix-table binds come out as sequences after the prefix (``ctrl+space x``);
``-n``/root binds as plain chords; other tables (``copy-mode-vi``) as modes.
Every row is scoped to the tmux foreground process, since the terminal
emulator sees the key first.
"""

from __future__ import annotations

import shlex
from pathlib import Path

from .. import chords
from ..model import Coverage, Row, When
from ._util import missing, short

TARGET = ".config/tmux/tmux.conf"
APP = "tmux"


def _lines(text: str) -> list[tuple[int, str]]:
    out, buf, start = [], "", 0
    for n, line in enumerate(text.splitlines(), 1):
        if not buf:
            start = n
        if line.rstrip().endswith("\\"):
            buf += line.rstrip()[:-1] + " "
            continue
        out.append((start, buf + line))
        buf = ""
    return out


def _flags(args: list[str], with_value: set[str]) -> tuple[dict[str, str | bool], list[str]]:
    flags: dict[str, str | bool] = {}
    i = 0
    while i < len(args) and args[i].startswith("-") and len(args[i]) > 1:
        tok = args[i][1:]
        for j, f in enumerate(tok):
            if f in with_value:
                rest = tok[j + 1 :]
                if rest:
                    flags[f] = rest
                else:
                    i += 1
                    flags[f] = args[i] if i < len(args) else ""
                break
            flags[f] = True
        i += 1
    return flags, args[i:]


def parse(home: Path, path: Path, label: str, seen: set[Path]) -> tuple[list[Row], str, list[str]]:
    rows: list[Row] = []
    notes: list[str] = []
    prefix = "ctrl+b"
    text = path.read_text()
    for n, line in _lines(text):
        try:
            words = shlex.split(line, comments=True)
        except ValueError:
            continue
        if not words:
            continue
        cmd, args = words[0], words[1:]
        src = f"{label}:{n}"
        if cmd in ("source-file", "source"):
            _, files = _flags(args, set())
            for f in files:
                p = Path(f.replace("~", str(home), 1)) if f.startswith("~") else path.parent / f
                if p.is_file() and p.resolve() not in seen:
                    seen.add(p.resolve())
                    r, pfx, nt = parse(home, p, f"~/{p.relative_to(home)}" if p.is_relative_to(home) else str(p), seen)
                    rows.extend(r)
                    notes.extend(nt)
                    prefix = pfx if pfx != "ctrl+b" else prefix
                else:
                    notes.append(f"source-file {f} not read")
        elif cmd in ("set", "set-option") and args:
            _, rest = _flags(args, {"t"})
            if len(rest) >= 2 and rest[0] == "prefix":
                prefix = chords.tmux_key(rest[1])
        elif cmd in ("bind", "bind-key"):
            flags, rest = _flags(args, {"T", "N"})
            if not rest:
                continue
            key, command = chords.tmux_key(rest[0]), rest[1:]
            table = "root" if flags.get("n") else str(flags.get("T", "prefix"))
            action = str(flags["N"]) if "N" in flags else short(" ".join(command)) or "(nothing)"
            kind = "bind"
            if command[:1] == ["switch-client"] and "-T" in command:
                kind, action = "prefix", f"enter {command[command.index('-T') + 1]} table"
            rows.append(_row(table, key, action, kind, src))
        elif cmd in ("unbind", "unbind-key"):
            flags, rest = _flags(args, {"T"})
            if flags.get("a") or not rest:
                continue
            table = "root" if flags.get("n") else str(flags.get("T", "prefix"))
            rows.append(_row(table, chords.tmux_key(rest[0]), "removed", "unbind", src))
    return rows, prefix, notes


def _row(table: str, key: str, action: str, kind: str, src: str) -> Row:
    # The prefix table's chord is filled in once the prefix is known.
    mode = None if table in ("root", "prefix") else table
    chord = f"\0{key}" if table == "prefix" else key
    return Row("terminal", APP, chord, action, kind=kind, when=When(fg_proc_in=["tmux"], mode=mode), source=src)


def collect(home: Path, repo: Path | None = None) -> tuple[list[Row], list[Coverage]]:
    path = home / TARGET
    if not path.is_file():
        return [], [missing(APP, TARGET)]
    rows, prefix, notes = parse(home, path, f"~/{TARGET}", {path.resolve()})
    for r in rows:
        if r.chord.startswith("\0"):
            r.chord = f"{prefix} {r.chord[1:]}"
    rows.insert(0, Row("terminal", APP, prefix, "tmux prefix", kind="prefix", when=When(fg_proc_in=["tmux"]), source=f"~/{TARGET}"))
    status = "partial" if notes else "scanned"
    return rows, [Coverage(APP, status, "; ".join(notes) or f"~/{TARGET}", len(rows))]
