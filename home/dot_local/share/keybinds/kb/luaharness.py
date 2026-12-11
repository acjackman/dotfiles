"""Run ``harness.lua`` against a config under whichever Lua is installed."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

HARNESS = Path(__file__).with_name("harness.lua")


class LuaUnavailable(Exception):
    pass


def interpreter() -> list[str]:
    """First usable Lua: $KEYBINDS_LUA, lua5.4, lua, luajit, then nvim -l."""
    override = os.environ.get("KEYBINDS_LUA")
    if override:
        if shutil.which(override.split()[0]):
            return override.split()
        raise LuaUnavailable(f"KEYBINDS_LUA={override} not found")
    for cand in ("lua5.4", "lua", "luajit"):
        path = shutil.which(cand)
        if path:
            return [path]
    nvim = shutil.which("nvim")
    if nvim:
        return [nvim, "-l"]
    raise LuaUnavailable("no lua5.4, lua, luajit or nvim on PATH")


def run(mode: str, config: Path) -> list[dict[str, Any]]:
    cmd = [*interpreter(), str(HARNESS), mode, str(config)]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30, cwd="/", check=False)
    records = [json.loads(line) for line in proc.stdout.splitlines() if line.startswith("{")]
    errors = [r["msg"] for r in records if r.get("type") == "error"]
    if errors or proc.returncode != 0:
        detail = "; ".join(errors) or proc.stderr.strip() or f"exit {proc.returncode}"
        raise RuntimeError(f"harness failed on {config}: {detail}")
    return records
