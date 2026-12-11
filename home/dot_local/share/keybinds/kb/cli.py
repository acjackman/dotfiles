"""`keybinds` command line.

    keybinds collect [--home DIR]   every binding found, as JSON lines
    keybinds check   [--home DIR]   conflicts + coverage; exit 1 on confirmed conflicts
    keybinds export --context NAME=DIR ... [--out FILE] [--check]
                                    markdown inventory across rendered profiles

``--home`` points at the directory holding deployed configs ($HOME by
default), so the check reads what this machine actually runs. ``--repo`` is
the chezmoi repo root, for sources that never deploy (the macOS hotkeys run
script, goku's EDN); by default it's found with ``chezmoi source-path``.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

from . import chords, engine, export
from .model import Coverage, Row
from .sources import collect_all

SNAPSHOT = Path(".local/state/dotfiles/keybinds/snapshot.txt")
CONFIG = ".config/keybinds/sources.toml"
SOURCE_CONFIG = "home/dot_config/keybinds/sources.toml"


def find_repo() -> Path | None:
    chezmoi = shutil.which("chezmoi")
    if not chezmoi:
        return None
    # DEFAULTS_SYNC_RENDERING keeps the read-source-state hook from snapshotting plists.
    env = {**os.environ, "DEFAULTS_SYNC_RENDERING": "1"}
    proc = subprocess.run([chezmoi, "source-path"], capture_output=True, text=True, env=env, check=False)
    if proc.returncode != 0 or not proc.stdout.strip():
        return None
    return Path(proc.stdout.strip()).parent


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
    p.add_argument("command", choices=["collect", "check", "export"])
    p.add_argument("--home", type=Path, default=Path(os.environ.get("HOME", "~")).expanduser())
    p.add_argument("--repo", help="chezmoi repo root; 'none' to skip repo-only sources")
    p.add_argument("--json", action="store_true", help="check: print conflicts as JSON")
    p.add_argument("--context", action="append", default=[], metavar="NAME=DIR", help="export: a rendered profile")
    p.add_argument("--out", type=Path, help="export: write here instead of stdout")
    p.add_argument("--check", action="store_true", help="export: exit 1 if --out differs from a fresh export")
    args = p.parse_args(argv)

    if args.repo == "none":
        repo = None
    elif args.repo:
        repo = Path(args.repo)
    else:
        repo = find_repo()

    if args.command == "export":
        return run_export(args, repo)

    rows, coverage = collect_all(args.home, repo)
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
    status = report(rows, coverage, conflicts)
    snapshot(rows, args.home / SNAPSHOT)
    return status


def _key(r: Row) -> str:
    on = "" if r.enabled else " (off)"
    return f"{r.app}: {chords.display(r.chord)} → {r.action}{on}"


def snapshot(rows: list[Row], path: Path, out=sys.stdout, limit: int = 10) -> None:
    """Save this run's bindings and print what changed since the last one."""
    now = sorted({_key(r) for r in rows})
    if path.is_file():
        before = set(path.read_text().splitlines())
        added, removed = sorted(set(now) - before), sorted(before - set(now))
        if added or removed:
            print(f"since last check: +{len(added)} -{len(removed)}", file=out)
            for sign, group in (("+", added), ("-", removed)):
                for line in group[:limit]:
                    print(f"  {sign} {line}", file=out)
                if len(group) > limit:
                    print(f"  {sign} … {len(group) - limit} more", file=out)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(now) + "\n")
    except OSError as e:
        print(f"keybinds: snapshot not saved: {e}", file=sys.stderr)


def run_export(args: argparse.Namespace, repo: Path | None) -> int:
    if not args.context:
        print("keybinds export: give at least one --context NAME=DIR", file=sys.stderr)
        return 2
    contexts = {}
    for spec in args.context:
        name, _, d = spec.partition("=")
        contexts[name] = Path(d)
    intended = load_intended(repo / SOURCE_CONFIG) if repo else []
    text = export.build(contexts, repo, intended)
    if args.out is None:
        sys.stdout.write(text)
        return 0
    if args.check:
        current = args.out.read_text() if args.out.is_file() else ""
        if current != text:
            print(f"{args.out} is out of date: run `mise run keybinds` and commit the result", file=sys.stderr)
            return 1
        print(f"{args.out} is up to date")
        return 0
    args.out.write_text(text)
    print(f"wrote {args.out}")
    return 0
