"""Row and coverage types shared by every source."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class When:
    """Context a binding is active in. ``None`` means unconstrained."""

    app_in: list[str] | None = None
    app_not_in: list[str] | None = None
    fg_proc_in: list[str] | None = None
    fg_proc_not_in: list[str] | None = None
    mode: str | None = None
    expr: str | None = None

    def merged(self, other: When) -> When:
        """Combine two contexts; ``other`` wins where both set a field."""
        out = When(**asdict(self))
        for k, v in asdict(other).items():
            if v is not None:
                setattr(out, k, v)
        return out

    def to_dict(self) -> dict[str, Any]:
        return {k: v for k, v in asdict(self).items() if v is not None}


@dataclass
class Row:
    layer: str  # remap | os | global | app | terminal | tui
    app: str  # tool that owns the binding (Hammerspoon, Rex, ...)
    chord: str  # canonical chord, or space-separated sequence
    action: str
    kind: str = "bind"  # bind | unbind | remap | prefix
    to_chord: str | None = None
    when: When = field(default_factory=When)
    extras: list[str] = field(default_factory=list)
    source: str = ""
    managed: bool = True
    enabled: bool = True

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["when"] = self.when.to_dict()
        return {k: v for k, v in d.items() if v not in (None, [], {})}


@dataclass
class Coverage:
    source: str
    status: str  # scanned | partial | unavailable | unsupported
    detail: str = ""
    rows: int = 0
