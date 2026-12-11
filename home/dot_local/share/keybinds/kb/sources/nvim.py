"""Neovim: the repo's own keymaps, read statically from the Lua config.

Covers ``vim.keymap.set`` calls with literal mode and lhs, lazy.nvim plugin
``keys = { ... }`` specs, and which-key groups (as prefixes). LazyVim's own
defaults and maps a plugin sets up at runtime aren't in these files, so
coverage is always partial.
"""

from __future__ import annotations

import re
from pathlib import Path

from .. import chords
from ..model import Coverage, Row, When

DIR = ".config/nvim"
APP = "nvim"
_STR = r"""(?:"((?:\\.|[^"\\])*)"|'((?:\\.|[^'\\])*)')"""
_KEYMAP = re.compile(r"vim\.keymap\.set\s*\(")
_KEYS = re.compile(r"\bkeys\s*=\s*\{")
_LEADER = re.compile(r"vim\.g\.(maplocalleader|mapleader)\s*=\s*" + _STR)
# which-key spec entries: { "<leader>n", group = "notes", ... } on one line.
_GROUP = re.compile(r"\{\s*" + _STR + r"\s*,[^{}\n]*?\bgroup\s*=\s*" + _STR)
_DISABLED = re.compile(r"^\s*if\s+true\s+then\s+return\s+\{\s*\}\s+end", re.MULTILINE)
# vscode-neovim specs return early unless Neovim runs inside VS Code.
_VSCODE_ONLY = re.compile(r"^\s*if\s+not\s+vim\.g\.vscode\s+then\s+return\s+\{\s*\}\s+end")


def _strip_comments(text: str) -> str:
    # Line comments only; keeps offsets stable by blanking rather than deleting.
    out = []
    for line in text.splitlines(keepends=True):
        s = line.lstrip()
        out.append(re.sub(r"[^\n]", " ", line) if s.startswith("--") else line)
    return "".join(out)


def _balanced(text: str, start: int, open_c: str, close_c: str) -> str:
    """Text from ``start`` (just after an opener) to its matching closer."""
    depth, i, quote = 1, start, None
    while i < len(text) and depth:
        c = text[i]
        if quote:
            if c == "\\":
                i += 1
            elif c == quote:
                quote = None
        elif c in "'\"":
            quote = c
        elif c == open_c:
            depth += 1
        elif c == close_c:
            depth -= 1
        i += 1
    return text[start : i - 1]


def _top_items(body: str) -> list[str]:
    """``{ ... }`` items at depth 1 of a table body."""
    items, i = [], 0
    while (j := body.find("{", i)) >= 0:
        inner = _balanced(body, j + 1, "{", "}")
        items.append(inner)
        i = j + len(inner) + 2
    return items


def _strings(text: str) -> list[str]:
    return [a or b for a, b in re.findall(_STR, text)]


def _field(text: str, name: str) -> str | None:
    m = re.search(rf"\b{name}\s*=\s*" + _STR, text)
    return (m.group(1) or m.group(2)) if m else None


def _modes(text: str | None) -> list[str]:
    if text is None:
        return ["n"]
    t = text.strip()
    if t.startswith("{"):
        return _strings(t) or ["n"]
    s = _strings(t)
    return s[:1] or ["n"]


def _split_args(call: str) -> list[str]:
    args, depth, cur, quote = [], 0, [], None
    for c in call:
        if quote:
            quote = None if c == quote else quote
        elif c in "'\"":
            quote = c
        elif c in "({[":
            depth += 1
        elif c in ")}]":
            depth -= 1
        elif c == "," and depth == 0:
            args.append("".join(cur).strip())
            cur = []
            continue
        cur.append(c)
    args.append("".join(cur).strip())
    return args


def collect(home: Path, repo: Path | None = None) -> tuple[list[Row], list[Coverage]]:
    root = home / DIR
    files = sorted(p for p in root.rglob("*.lua") if p.is_file()) if root.is_dir() else []
    if not files:
        return [], [Coverage(APP, "unavailable", f"~/{DIR} not found")]
    texts = {p: _strip_comments(p.read_text()) for p in files}
    leader, local = " ", "\\"
    for t in texts.values():
        for m in _LEADER.finditer(t):
            v = m.group(2) if m.group(2) is not None else m.group(3)
            if m.group(1) == "mapleader":
                leader = v
            else:
                local = v
    keys = lambda lhs: chords.vim_keys(lhs, leader=leader, localleader=local)
    rows: list[Row] = []
    for path, text in texts.items():
        if _DISABLED.search(text[:400]):
            continue
        label = f"~/{path.relative_to(home)}"
        only = "vim.g.vscode" if _VSCODE_ONLY.match(" ".join(text.split())) else None

        def line(pos: int, text: str = text) -> int:
            return text.count("\n", 0, pos) + 1

        def emit(
            lhs: str,
            action: str,
            modes: list[str],
            pos: int,
            kind: str = "bind",
            expr: str | None = None,
            only: str | None = only,
            label: str = label,
        ) -> None:
            for m in modes:
                when = When(fg_proc_in=["nvim"], mode=m, expr=expr or only)
                rows.append(Row("tui", APP, keys(lhs), action, kind=kind, when=when, source=f"{label}:{line(pos)}"))

        for m in _KEYMAP.finditer(text):
            args = _split_args(_balanced(text, m.end(), "(", ")"))
            if len(args) < 3 or not _strings(args[1]) or not re.fullmatch(_STR, args[1]):
                continue
            lhs = _strings(args[1])[0]
            rhs = _strings(args[2])[0] if re.fullmatch(_STR, args[2]) else None
            opts = args[3] if len(args) > 3 else ""
            nop = rhs is not None and rhs.lower() == "<nop>"
            action = _field(opts, "desc") or rhs or "lua function"
            expr = "buffer-local" if re.search(r"\bbuffer\s*=", opts) else None
            emit(lhs, "disabled" if nop else action, _modes(args[0]), m.start(), "unbind" if nop else "bind", expr)
        for m in _KEYS.finditer(text):
            body = _balanced(text, m.end(), "{", "}")
            for item in _top_items(body):
                s = _strings(item.split(",", 1)[0])
                if not s:
                    continue
                mode_m = re.search(r"\bmode\s*=\s*(\{[^}]*\}|" + _STR + ")", item)
                ft = _field(item, "ft")
                desc = _field(item, "desc") or "plugin key"
                # LazyVim marks a which-key group with a "+name" desc;
                # { "<lhs>", false } switches off a plugin's default key.
                kind = "prefix" if desc.startswith("+") else "bind"
                if re.match(r"\s*" + _STR + r"\s*,\s*false\b", item):
                    kind, desc = "unbind", "disabled"
                emit(s[0], desc, _modes(mode_m.group(1) if mode_m else None),
                     m.end() + body.find(item), kind, expr=f"ft={ft}" if ft else None)
        for m in _GROUP.finditer(text):
            emit(m.group(1) or m.group(2), f"group: {m.group(3) or m.group(4)}", ["n"], m.start(), "prefix")
    detail = "repo keymaps, plugin keys, which-key groups; LazyVim defaults not scanned"
    return rows, [Coverage(APP, "partial", detail, len(rows))]
