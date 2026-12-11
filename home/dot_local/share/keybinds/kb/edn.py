"""Minimal EDN reader: maps, vectors, lists, keywords, strings, numbers, booleans, nil.

Enough for goku's karabiner.edn. Keywords become plain strings without the
colon; dashes in map keys are left alone (callers normalize).
"""

from __future__ import annotations

import re
from typing import Any

_TOKEN = re.compile(
    r"""
    (?P<ws>[\s,]+|;[^\n]*)
  | (?P<open>[\[{(])
  | (?P<close>[\]})])
  | (?P<string>"(?:\\.|[^"\\])*")
  | (?P<atom>[^\s,\[\]{}()";]+)
    """,
    re.VERBOSE,
)


def loads(text: str) -> Any:
    tokens = [m for m in _TOKEN.finditer(text) if m.lastgroup != "ws"]
    pos = 0

    def read() -> Any:
        nonlocal pos
        if pos >= len(tokens):
            raise ValueError("unexpected end of EDN")
        m = tokens[pos]
        pos += 1
        kind, tok = m.lastgroup, m.group()
        if kind == "open":
            close = {"[": "]", "{": "}", "(": ")"}[tok]
            items = []
            while pos < len(tokens) and tokens[pos].group() != close:
                items.append(read())
            if pos >= len(tokens):
                raise ValueError(f"unclosed {tok}")
            pos += 1
            if tok == "{":
                if len(items) % 2:
                    raise ValueError("map with odd number of forms")
                return dict(zip(items[::2], items[1::2], strict=True))
            return items
        if kind == "close":
            raise ValueError(f"unexpected {tok}")
        if kind == "string":
            return bytes(tok[1:-1], "utf-8").decode("unicode_escape")
        return _atom(tok)

    value = read()
    if pos != len(tokens):
        raise ValueError("trailing forms after EDN value")
    return value


def _atom(tok: str) -> Any:
    if tok.startswith(":"):
        return tok[1:]
    if tok in ("true", "false"):
        return tok == "true"
    if tok == "nil":
        return None
    try:
        return int(tok)
    except ValueError:
        pass
    try:
        return float(tok)
    except ValueError:
        return tok
