"""JSON with comments and trailing commas (VS Code settings files)."""

from __future__ import annotations

import json
import re
from typing import Any

# Strings first, so "//" inside one survives; then comments and trailing commas.
_TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|//[^\n]*|/\*.*?\*/|,(?=\s*[\]}])', re.DOTALL)


def loads(text: str) -> Any:
    def keep(m: re.Match[str]) -> str:
        t = m.group(0)
        return t if t.startswith('"') else ""

    return json.loads(_TOKEN.sub(keep, text))
