"""Neovim keymaps as a running Neovim has them, every plugin loaded.

Catches what the static scan can't: LazyVim's defaults, maps plugins set
when they load (opencode's sample ``-`` once took oil's that way) and
which-key's. Doctor only: it runs the deployed config, so it needs the
plugins installed (``~/.local/share/nvim/lazy``). When it works, the
doctor uses it in place of the static ``nvim`` rows.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

from .. import chords
from ..model import Coverage, Row, When

APP = "nvim"
COVERAGE = "nvim live"
LIVE = True
REPLACES = "nvim"
MARK = "KEYBINDS_JSON:"
MODES = ("n", "x", "s", "o", "i", "c", "t")

# Load every lazy plugin, then dump global maps (buffer-local ones belong to
# whatever buffer is open). `<Plug>`/`<SNR>` maps are internal plumbing.
DUMP = f"""
local ok, lazy = pcall(require, "lazy")
if ok then pcall(lazy.load, {{ plugins = lazy.plugins(), wait = true }}) end
local out = {{}}
for _, m in ipairs({{ {", ".join(f'"{m}"' for m in MODES)} }}) do
  for _, k in ipairs(vim.api.nvim_get_keymap(m)) do
    if not k.lhs:match("^<Plug>") and not k.lhs:match("^<SNR>") then
      local info = k.sid and k.sid > 0 and vim.fn.getscriptinfo({{ sid = k.sid }})[1]
      out[#out + 1] = {{ mode = m, lhs = k.lhs, desc = k.desc, rhs = k.rhs,
        src = info and info.name or nil, line = k.lnum }}
    end
  end
end
io.stdout:write("{MARK}" .. vim.json.encode({{ leader = vim.g.mapleader or "\\\\",
  localleader = vim.g.maplocalleader or "\\\\", maps = out }}) .. "\\n")
vim.cmd("qa!")
"""


def collect(home: Path, repo: Path | None = None) -> tuple[list[Row], list[Coverage]]:
    nvim = shutil.which("nvim")
    if nvim is None:
        return [], [Coverage(COVERAGE, "unavailable", "nvim not on PATH")]
    if not (home / ".local/share/nvim/lazy/lazy.nvim").is_dir():
        return [], [Coverage(COVERAGE, "unavailable", "plugins not installed (~/.local/share/nvim/lazy)")]
    env = {
        **os.environ,
        "HOME": str(home),
        "XDG_CONFIG_HOME": str(home / ".config"),
        "XDG_DATA_HOME": str(home / ".local/share"),
        "XDG_STATE_HOME": str(home / ".local/state"),
    }
    try:
        res = subprocess.run(
            [nvim, "--headless", "-i", "NONE", "-c", f"lua {DUMP}"],
            capture_output=True, text=True, timeout=60, env=env, cwd=str(home), check=False,
        )  # fmt: skip
    except (OSError, subprocess.TimeoutExpired) as e:
        return [], [Coverage(COVERAGE, "unavailable", f"nvim failed: {e}")]
    line = next((x for x in res.stdout.splitlines() if x.startswith(MARK)), None)
    if line is None:
        tail = (res.stderr or res.stdout).strip().splitlines()[-1:] or ["no output"]
        return [], [Coverage(COVERAGE, "unavailable", f"nvim gave no keymaps: {tail[0][:120]}")]
    data = json.loads(line[len(MARK):])
    rows: list[Row] = []
    for k in data["maps"]:
        lhs = k["lhs"]
        chord = chords.vim_keys(lhs, leader=data["leader"], localleader=data["localleader"])
        action = k.get("desc") or k.get("rhs") or "lua function"
        nop = (k.get("rhs") or "").lower() == "<nop>"
        src = k.get("src") or "nvim"
        src = src.replace(str(home), "~", 1)
        rows.append(Row(
            "tui", APP, chord, "disabled" if nop else action, kind="unbind" if nop else "bind",
            when=When(fg_proc_in=["nvim"], mode=k["mode"]),
            source=f"{src}:{k['line']}" if k.get("line") else src, managed=src.startswith("~/.config/nvim"),
        ))  # fmt: skip
    return rows, [Coverage(COVERAGE, "scanned", "every plugin loaded; global maps", len(rows))]
