"""The YAML subset lazygit and gh-dash configs use: block maps and lists,
plain or quoted scalars, flow lists of scalars, and ``|``/``>`` block text.
No anchors, tags or multi-document streams (stdlib has no YAML parser).
"""

from __future__ import annotations

import re
from typing import Any

_COMMENT = re.compile(r"""\s+#.*$""")


def _strip(line: str) -> str:
    # Drop a trailing comment unless the # sits inside quotes.
    out, quote = [], None
    for i, c in enumerate(line):
        if quote:
            if c == quote:
                quote = None
        elif c in "'\"":
            quote = c
        elif c == "#" and (i == 0 or line[i - 1] in " \t"):
            break
        out.append(c)
    return "".join(out).rstrip()


def _scalar(text: str) -> Any:
    t = text.strip()
    if not t:
        return None
    if t[0] == t[-1] and t[0] in "'\"" and len(t) > 1:
        body = t[1:-1]
        return body.replace("''", "'") if t[0] == "'" else body.encode().decode("unicode_escape")
    if t.startswith("[") and t.endswith("]"):
        inner = t[1:-1].strip()
        return [_scalar(p) for p in _split_flow(inner)] if inner else []
    if t in ("true", "false"):
        return t == "true"
    if t in ("null", "~"):
        return None
    if re.fullmatch(r"-?\d+", t):
        return int(t)
    return t


def _split_flow(text: str) -> list[str]:
    parts, cur, quote = [], [], None
    for c in text:
        if quote:
            quote = None if c == quote else quote
        elif c in "'\"":
            quote = c
        elif c == ",":
            parts.append("".join(cur))
            cur = []
            continue
        cur.append(c)
    parts.append("".join(cur))
    return parts


def loads(text: str) -> Any:
    raw = text.splitlines()
    lines: list[tuple[int, str, int]] = []  # indent, content, raw index
    for n, line in enumerate(raw):
        s = _strip(line)
        if s.strip() and not s.lstrip().startswith("#") and s.strip() != "---":
            lines.append((len(s) - len(s.lstrip()), s.strip(), n))
    pos = 0

    def block_text(indent: int, start_raw: int, fold: bool) -> str:
        nonlocal pos
        body = []
        while pos < len(lines) and lines[pos][0] > indent:
            pos += 1
        end = lines[pos][2] if pos < len(lines) else len(raw)
        for line in raw[start_raw + 1 : end]:
            body.append(line.strip())
        return (" " if fold else "\n").join(b for b in body if b)

    def value(indent: int, rest: str, raw_n: int) -> Any:
        nonlocal pos
        if rest in ("|", "|-", ">", ">-", "|+", ">+"):
            return block_text(indent, raw_n, rest.startswith(">"))
        if rest:
            return _scalar(rest)
        if pos < len(lines) and (lines[pos][0] > indent or (lines[pos][0] == indent and lines[pos][1].startswith("- "))):
            return node(lines[pos][0])
        return None

    def node(indent: int) -> Any:
        nonlocal pos
        if lines[pos][1].startswith("- ") or lines[pos][1] == "-":
            items = []
            while pos < len(lines) and lines[pos][0] == indent and (lines[pos][1].startswith("- ") or lines[pos][1] == "-"):
                _, content, raw_n = lines[pos]
                inner = content[2:].strip() if content != "-" else ""
                pos += 1
                if re.match(r"""^[^'"\[{][^:]*:(\s|$)""", inner):
                    # "- key: value" opens a map whose keys sit at indent + 2.
                    lines.insert(pos, (indent + 2, inner, raw_n))
                    items.append(node(indent + 2))
                else:
                    items.append(value(indent, inner, raw_n))
            return items
        out: dict[str, Any] = {}
        while pos < len(lines) and lines[pos][0] == indent and not lines[pos][1].startswith("- "):
            _, content, raw_n = lines[pos]
            m = re.match(r"""^("[^"]*"|'[^']*'|[^:]+?):(?:\s+(.*))?$""", content)
            pos += 1
            if not m:
                continue
            key = _scalar(m.group(1))
            out[str(key)] = value(indent, (m.group(2) or "").strip(), raw_n)
        return out

    return node(lines[0][0]) if lines else None
