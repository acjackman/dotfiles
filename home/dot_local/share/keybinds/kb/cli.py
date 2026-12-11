"""`keybinds` command line.

    keybinds collect [--home DIR]   every binding found, as JSON lines
    keybinds check   [--home DIR]   conflicts + coverage; exit 1 on confirmed conflicts

``--home`` points at the directory holding deployed configs ($HOME by
default), so the check reads what this machine actually runs.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tomllib
from pathlib import Path

from . import chords, engine
from .model import Coverage, Row
from .sources import collect_all

CONFIG = ".config/keybinds/sources.toml"


def load_intended(path: Path) -> list[engine.Intended]:
    if not path.is_file():
        return []
    data = tomllib.loads(path.read_text())
    out = []
    for i in data.get("intended", []):
        out.append(engine.Intended(chords.parse_sequence(i["chord"]), list(i.get("apps", [])), i["reason"]))
    return out


def _where(r: Row) -> str:
    bits = []
    if r.when.app_in:
        bits.append("in " + ",".join(r.when.app_in))
    if r.when.fg_proc_not_in:
        bits.append("unless fg " + ",".join(r.when.fg_proc_not_in))
    if r.when.fg_proc_in:
        bits.append("when fg " + ",".join(r.when.fg_proc_in))
    if r.when.mode:
        bits.append(f"mode {r.when.mode}")
    return f" [{'; '.join(bits)}]" if bits else ""


def report(rows: list[Row], coverage: list[Coverage], conflicts: list[engine.Conflict], out=sys.stdout) -> int:
    marks = {"scanned": "✓", "partial": "~", "unavailable": "!", "unsupported": "-"}
    print(f"keybinds: {len(rows)} bindings", file=out)
    print("coverage:", file=out)
    for c in coverage:
        count = f" ({c.rows})" if c.rows else ""
        print(f"  {marks.get(c.status, '?')} {c.source}{count}: {c.detail}", file=out)
    confirmed = [c for c in conflicts if c.status == "confirmed"]
    for status, title in (("confirmed", "conflicts"), ("possible", "possible conflicts"), ("intended", "intended")):
        group = [c for c in conflicts if c.status == status]
        if not group:
            continue
        print(f"{title}:", file=out)
        for c in group:
            note = f" ({c.reason})" if c.reason and c.reason != "same chord" else ""
            print(f"  {'✗' if status == 'confirmed' else '·'} {chords.display(c.chord)}{note}", file=out)
            for r in (c.a, c.b):
                print(f"      {r.app}: {r.action}{_where(r)}  ({r.source})", file=out)
    if not conflicts:
        print("no conflicts", file=out)
    return 1 if confirmed else 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="keybinds", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("command", choices=["collect", "check"])
    p.add_argument("--home", type=Path, default=Path(os.environ.get("HOME", "~")).expanduser())
    p.add_argument("--json", action="store_true", help="check: print conflicts as JSON")
    args = p.parse_args(argv)

    rows, coverage = collect_all(args.home)
    if args.command == "collect":
        for r in rows:
            print(json.dumps(r.to_dict(), ensure_ascii=False))
        for c in coverage:
            print(json.dumps({"coverage": c.source, "status": c.status, "detail": c.detail, "rows": c.rows}))
        return 0

    conflicts = engine.find(rows, load_intended(args.home / CONFIG))
    if args.json:
        for c in conflicts:
            print(json.dumps({"chord": c.chord, "status": c.status, "reason": c.reason,
                              "a": c.a.to_dict(), "b": c.b.to_dict()}, ensure_ascii=False))  # fmt: skip
        return 1 if any(c.status == "confirmed" for c in conflicts) else 0
    return report(rows, coverage, conflicts)
