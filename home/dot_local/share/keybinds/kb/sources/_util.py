"""Small helpers shared by the file-reading sources."""

from __future__ import annotations

from ..model import Coverage


def missing(app: str, target: str) -> Coverage:
    return Coverage(app, "unavailable", f"~/{target} not found")


def short(text: str, n: int = 70) -> str:
    t = " ".join(str(text).split())
    return t if len(t) <= n else t[: n - 1] + "…"
