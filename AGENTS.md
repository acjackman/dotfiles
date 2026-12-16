# Chezmoi Dotfiles - Development Guide

## Overview

This repository manages dotfiles using [chezmoi](https://www.chezmoi.io/). Source files here are deployed to their target locations (`~/.config/`, `~/`, etc.).

**Golden rule: ALWAYS edit chezmoi source files, never deployed files.** Changes to deployed files are overwritten on next `chezmoi apply`.

## Repo Layout

`.chezmoiroot` points chezmoi at `home/`, so **only `home/` is the chezmoi source**. Everything at the repo root (`AGENTS.md`, `README.md`, `docs/`, `.github/`, `tests/`, `data/`, `bootstrap.sh`, `.claude/`, `.mise.toml`) is repo tooling and never deploys. Special files (`.chezmoiignore`, `.chezmoiremove`, `.chezmoidata/`, `.chezmoitemplates/`, `.chezmoiexternal.toml`, `.chezmoi.toml.tmpl`, `.chezmoiversion`) live in `home/`.

**Source paths in these docs are written from the repo root (`home/dot_config/...`).** `data/` stays at the repo root; templates reach it with `{{ dir .chezmoi.sourceDir }}/data/...` (and `include "../data/..."`), because `.chezmoi.sourceDir` is `home/`. Per-directory `CLAUDE.md` files inside `home/` stay in `home/.chezmoiignore` (`**/CLAUDE.md`); the paths they mention (`dot_config/...`, `.chezmoitemplates/...`) are relative to `home/`.

## Quick Reference

- **Apply changes:** use the `/apply` skill (never `chezmoi apply --force`)
- **Preview changes:** `chezmoi diff`
- **File mapping:** `dot_` → `.`, `private_` → mode 0600, `executable_` → mode 0755
- **Find a config:** look in `home/dot_config/` (e.g., `~/.config/zsh/` → `home/dot_config/zsh/`)
- **Check for generators:** look for `run_onchange_*` scripts before editing config files
- **Removing/renaming files:** add old target path to `home/.chezmoiremove`

## Detailed Documentation

For in-depth guidance, see the `docs/` directory:

- **`docs/chezmoi.md`** — Chezmoi workflow, file name mapping, finding files, special files (`home/.chezmoiignore`, `home/.chezmoiremove`, `.chezmoiexternal`, etc.), and commands
- **`docs/code-style.md`** — Shell, Python, Lua, and template conventions; functions vs scripts; chezmoi naming conventions
- **`docs/git-workflows.md`** — Bare repository structure, worktrees, and worktrunk (`wt`) usage
- **`docs/chezmoi-worktrees.md`** — How chezmoi interacts with git worktrees; applying from non-default worktrees
- **`docs/docs-guide.md`** — How this documentation is structured and maintained

## Directory-Specific Docs

Many directories contain their own `CLAUDE.md` with instructions specific to that tool/config (reload commands, generated file warnings, etc.). These auto-load when working in that directory.

### Configs with Special Apply Instructions

Some configs require extra steps or alternative apply methods (especially from worktrees). Always check the directory `CLAUDE.md` before applying:

- **`data/karabiner/`** — Run `goku` directly instead of `chezmoi apply`
- **`home/dot_config/nvim/`** — Run `nvim --headless "+Lazy! restore" +qa` directly
- **`home/private_Library/.../Cursor/User/`** — Install extensions via `cursor --install-extension` directly
- **`data/mise/`** — Run `mise upgrade` directly

## Claude Code Skills

Skills (slash commands like `/spawn`, `/apply`) are defined in `home/dot_claude/skills/`. Each skill directory contains a `SKILL.md` and optional helper scripts. These deploy to `~/.claude/skills/` via chezmoi.

**Always edit the chezmoi source in `home/dot_claude/skills/`, not the deployed files in `~/.claude/skills/`.**

**Mods** (Claude Code plugins with a hooks module, e.g. `/bye`) live in `home/dot_claude/mods/<name>/` and deploy to `~/.claude/mods/<name>/`. The settings generator puts every mod dir in `env.CLAUDE_CODE_PLUGIN_DIRS` of each config dir's `settings.json`, so adding a folder there is all it takes to load a mod everywhere.

**Third-party skills** (e.g. `t3dotgg/tstack`, `mattpocock/skills`) are listed in `home/.chezmoidata/agent-skills.yaml` with one pinned commit per repo. `home/.chezmoiexternal.toml` extracts each into `~/.config/agents/skills/<name>` (an exact dir, so unlisted skills are removed); `~/.agents/skills` symlinks there for Codex and other agents, and `home/dot_claude/run_after_link-agent-skills.sh.tmpl` links them into `~/.claude/skills`. Add, remove or bump skills in the data file — never with `npx skills add -g`, which writes into the managed dir and is wiped on apply. Bump a repo as a whole after reviewing the upstream diff, since skills in a suite call each other.

## Claude Code profiles

A profile is a config dir under `~/.config/claude/profiles/<name>/`, selected with `CLAUDE_CONFIG_DIR`. The dirs aren't chezmoi-managed; every generator in `home/dot_claude/` (settings, plugins, MCP servers, CLAUDE.md, skills) and the Rex scripts loop over whichever exist, so a new dir is picked up on the next apply. Each has its own login, sessions and history.

- **`~/.claude`**: no session uses it on moov machines, where `data/mise/moov.toml` sets `CLAUDE_CONFIG_DIR` to `moov-team` globally. It stays as the shared source the profiles link to (skills, mods, statusline), and keeps `forceLoginMethod: console` so anything that still lands there bills to the API, not the Team seat.
- **`personal`**: personal subscription (`forceLoginMethod: claudeai`). Personal repos set it in `.mise.local.toml`.
- **`moov-team`**: the Moov Claude Team seat (`forceLoginMethod: claudeai`). The default on moov machines, since its subscription limits are the bigger pool; `claude-team` pins it to a repo.
- **`moov-api`**: the Moov API org (`forceLoginMethod: console`). `claude-api` pins it to a repo.

`forceLoginOrgUUID` pins a profile's sign-in to one organization (all three here; the Console and Team orgs are different orgs, both named Moov). The UUIDs live in the machine-local chezmoi config as `[data.claude_org_uuids]` (profile name → UUID), which `home/.chezmoi.toml.tmpl` carries across `chezmoi init`; they stay out of this public repo.

`claude-team` and `claude-api` wrap `claude-profile <name> [claude args]`, which starts claude on the profile and, inside a git repo, writes `CLAUDE_CONFIG_DIR` to the worktree root's local mise config (whichever file already sets it, else the existing local file mise ranks highest, else a new `.mise.local.toml`), so plain `claude` there stays on that profile.

Plugins come from `home/dot_claude/plugins.json` `.extras` for the profile's name, and for its prefix before a dash (`moov-team` and `moov-api` get `moov`). `moov-*` profiles also get the Honeycomb OTEL env, `auto` permission mode in `claude-yolo`, and a wider Bash sandbox: `home/dot_claude/sandbox-moov.json` merges over `home/dot_claude/sandbox.json` (arrays union), adding the hosts, Unix sockets and write paths their tools need (`~/dev/moov` for bare-layout git dirs and sibling worktrees, with git hooks and config there still denied, as are `~/.aws/config` and `~/.kube/config`) and reopening only `~/.config/gcloud` and `~/.aws` from the credentials the sandbox hides. Every profile's base sandbox (`home/dot_claude/sandbox.json`) lets Go fetch modules: writes to `~/.local/go/pkg/mod` and `pkg/sumdb` (so `GOPATH` is set in `env.sh`, which non-login agent shells read too) and the hosts `proxy.golang.org`, `sum.golang.org`, `storage.googleapis.com`. This chezmoi repo turns the sandbox off for itself in `.claude/settings.json`. Hand-edited settings such as `autoMode` aren't generated, so a new profile starts with a copy of them from `~/.claude/settings.json`.

## Doctor Scripts

`,doctor-*` scripts in `home/dot_local/bin/` apply common fixes for a specific subsystem. The comma prefix follows the convention used by other user-facing utility commands in this repo (sorts early in tab-completion, no clash with system binaries).

**Naming:** `,doctor-<subsystem>` — e.g. `,doctor-mise`.

**Contract:**

- **Idempotent** — safe to run unconditionally. Re-running on a healthy system should be a no-op.
- **No required arguments** for the common case. Flags are fine for opt-in behavior (e.g. `--dry-run`).
- **Exit 0 on success**, non-zero only on real failure the user must act on.
- **Self-describing** — print what's being fixed as it runs, so the user can tell which check tripped.

**Helpers** (the actual fix logic) live alongside in `home/dot_local/bin/` without the `,` prefix, so doctors stay thin wrappers and helpers can be reused.

**Current scripts:**

- **`,doctor-dotfiles`** — reports anything that leaves `~` out of step with the chezmoi source: (1) **replaced copies** waiting for review in `~/.local/state/dotfiles/replaced/<subsystem>/`, (2) **drift** from `chezmoi status -x scripts`, (3) **source repo** uncommitted changes and commits ahead of or behind upstream (as of the last fetch), (4) **`chezmoi doctor`** warnings, minus the dirty-tree checks (3 covers them) and the newer-version notice (topgrade's job). **Report-only, exits 1 on any finding**, since each needs a judgement call. Never call it from a chezmoi script: chezmoi holds its state lock during apply.
- **`,doctor-mise`** — re-runs each mise tool's inline `postinstall` via the `mise-post-install` helper. Workaround for [mise #6933](https://github.com/jdx/mise/discussions/6933), where `mise upgrade` skips per-tool postinstall hooks for asdf-backed tools (most visible with gcloud losing `gke-gcloud-auth-plugin` after upgrade).
- **`,doctor-worktrunk`** — scans bare worktree repos under `~/dev/*/*` and ensures each carries the worktrunk `.config/mise.local.toml` (`WORKTRUNK_WORKTREE_PATH = "../{{ branch | sanitize }}"`, `{% raw %}`-guarded) that the `,gr-*` helpers install, then `mise trust`s it. Applies fixes by default; `--dry-run` to preview, `--base DIR` to scan elsewhere.
- **`,doctor-prune`** — reclaims disk space via the `prune-caches` helper, in four tiers: (1) caches that regenerate for free (Homebrew downloads, uv, Go build/module cache, unused mise tool versions, pip/poetry/node-gyp), (2) logs over `--log-threshold` (default 512M), (3) expensive to rebuild (container images, HuggingFace models, Puppeteer browsers, Claude VM bundles), and (4) report-only — worktrees, Downloads, browser caches. **Exception to the "applies fixes by default" rule**: it reports by default and prunes only under `--apply` (tier 1+2) or `--all` (adds tier 3), because re-downloading tens of GB is a slow mistake to make by reflex. Tier 4 is never pruned here — worktrees hold uncommitted work and `wt remove` refuses a dirty tree, so that call belongs to `,g-cleanup-wt`; browser caches rebuild within a day. Logs are truncated with `: >` rather than `rm` so a running process's open fd keeps working instead of writing to a ghost inode that never frees space.
- **`,doctor-zsh`** — rebuilds the zsh completion dump via the `,zsh-cleanup-completions` helper. `compinit` runs with `-C` (trust the dump, rebuild only when missing or older than a day) because three uncached rebuilds per shell were costing ~1 s per new pane, so a freshly installed tool otherwise waits up to a day for Tab completion. The same helper runs from topgrade (`Rebuild Zsh Completions`) and from the chezmoi `run_onchange` hooks for `home/dot_config/zsh/` and `data/mise/`.
- **`,doctor-menubar`** — fixes menu bar auto-hide stuck open on macOS 27 via the `menubar-autohide` helper. Chest (the menu bar item hider) can pin MenuBarAgent's single menu bar window visible; quitting Chest, `killall MenuBarAgent` and reopening Chest clears it. "Stuck" means auto-hide is on (`_HIHideMenuBar = 1`), the Window Server `Menubar` window sits at its screen's top rather than above it, and the mouse isn't near a screen top. A healthy check is a no-op. Every run appends pre/post snapshots (prefs, process start times and versions, menu bar and Chest windows, screens, mouse, front app) to `~/.local/state/menubar-autohide/log.jsonl`, plus screenshots of each screen's top 80pt strip (menu bar + SketchyBar) in `shots/` beside it (newest 200 kept; needs Screen Recording permission; `--no-shots` skips); `--history [N]` tabulates them, `--check` never fixes, `--force` fixes regardless. Exits 1 if still stuck after the restart.
- **`,doctor-tuna`** — warns when the Tuna config fragments (`home/.chezmoitemplates/tuna/`) have gone stale. Tuna rewrites `~/.config/tuna/config.toml` from in-memory state on quit, on UI edits, and after a version migration, so every rewrite puts the chezmoi source behind the app and the next apply silently reverts it — which across a schema bump has failed Tuna's migration and silently dropped every leaf binding. Checks two independent signals: installed version vs `tuna_synced_version` in `home/.chezmoidata.yaml` (the early warning; the version moves before Tuna next saves) and deployed content vs what chezmoi would write. **Exception to the "applies fixes by default" rule:** it reports and exits 1 without fixing, because re-syncing means deciding per hunk which side is authoritative and splitting the result across three fragments. The non-lossy half of the guard is `home/dot_config/tuna/run_before_backup-tuna-config.sh.tmpl`, which snapshots the deployed file to `~/.local/state/dotfiles/replaced/tuna/` before any apply can overwrite it (one backup per distinct content).
- **`,doctor-keybinds`** — reports keybind conflicts via the `keybinds` helper (`keybinds collect` lists every binding as JSON lines; code in `home/dot_local/share/keybinds/kb/`, off PATH, stdlib-only). It reads the **deployed** configs, so it checks what this machine runs: Hammerspoon and Rex `init.lua` (executed under `lua5.4`/`lua`/`luajit`/`nvim -l` against a sandboxed mock API, callbacks included, so loops, modals and forwarded keystrokes come out; Rex's `dofile`/`require` targets run in the same sandbox, Spoons are checked for keys they bind on their own, and RecursiveBinder trees and `bindHotkeys` are modelled), Rex `Shortcuts/shortcuts.json`, Contexts' archived shortcuts in its defaults TOML, Tuna, AeroSpace (modes as sequences), Karabiner's compiled `karabiner.json` (else `data/karabiner/karabiner.edn`), VS Code/Cursor/T3 Code `keybindings.json` (T3's is its full default list patched by a `modify_` script, so the export shows only the patched entries), Ghostty, tmux (prefix-table binds as `ctrl+space x` sequences), zsh `bindkey`, lazygit/yazi/gh-dash overrides, and Neovim's own keymaps read statically (`vim.keymap.set`, lazy.nvim `keys`, which-key groups) for the export. The macOS symbolic hotkeys come from the repo's set-hotkeys script, found via `chezmoi source-path` (`--repo DIR`, or `--repo none` to skip). **Live sources** (doctor only, never the export): a headless Neovim with every plugin loaded (LazyVim's defaults included; it replaces the static nvim rows, except a repo map that something overrode at runtime, which comes out as a conflict with the winner; prefix maps inside nvim, like `gc`/`gcc`, aren't conflicts since nvim waits for the longer one), the `com.apple.symbolichotkeys` plist, with each managed id whose state no longer matches the script listed as drift (macOS upgrades turn them back on), and global hotkeys in the prefs of installed apps and their helper apps (sandboxed apps' through `defaults export`, since their containers are closed), decoded only from shapes shortcut libraries write (KeyboardShortcuts and CleanShot carbon JSON, MASShortcut archives, `keyCode`/`modifierFlags` JSON, Raycast's `Command-122`); other values are never read out, since prefs hold license keys. Each run saves the binding list to `~/.local/state/dotfiles/keybinds/snapshot.txt` and prints what changed since the last one. A Karabiner remap of a whole key makes any binding on that key a conflict (unreachable). Two bindings conflict when both are enabled, share a chord (or one starts the other's sequence) and their contexts overlap: app, foreground process (which implies a terminal app), mode. Two rows of one app gated by `when` clauses (VS Code) are the app's to resolve, not a conflict. What the code can't show goes in a `-- keybind:` comment above the bind: `-- keybind: app_in=<bundle id>` for a watcher-gated hotkey, `fg_proc_not_in=nvim,vim` for Rex's pass-to-Neovim keys, or a chord plus `action="…"` for a key grabbed by an event tap. Deliberate overlaps go in `home/dot_config/keybinds/sources.toml` as `[[intended]] chord, apps, reason` (a chord also covers sequences it starts, and two apps listed don't excuse a duplicate inside one of them); the doctor reads the deployed copy. **Report-only, exits 1 on a confirmed conflict**, since resolving one means choosing which app keeps the chord; sources it can't read (no Lua, file missing, unannotated event tap, external Rex plugins) are listed under coverage instead of failing.
  - **`docs/keybinds.md`** is the generated list of every binding, rendered from the source for the CI profiles (base, personal, moov; profile-only rows are tagged). Regenerate it with `mise run keybinds` (`.github/scripts/keybinds-export.sh`, which needs chezmoi and a Lua) after changing any keybind config; the CI `keybinds` job fails when it's stale. The export reads `[[intended]]` from the repo copy, so it's current before apply, and collapses each accepted overlap to one line.

**Replaced copies convention:** any script that overwrites or moves aside something chezmoi doesn't own (a generator rewriting a merged config, a pre-apply guard) saves the old version to `${XDG_STATE_HOME:-~/.local/state}/dotfiles/replaced/<subsystem>/` rather than a `.bak` beside the file. Copies wait there until reviewed and deleted. `run_after_zz-warn-replaced.sh` prints a one-line reminder on every apply while any exist. Current writers: agent-skills, tuna, sesh, rex (Shortcuts/shortcuts.json, which Rex rewrites from Settings > Keyboard), defaults (app-side setting changes, before chezmoi can overwrite them). (codex wrote them until its `config.toml` became a modify_ template; the old ones are in `replaced/codex/`.)

## App preferences (plist defaults)

App settings that live in a `defaults` domain are one TOML file per app (or per domain) in `home/dot_local/state/dotfiles/defaults/<app>.toml`, not `defaults write` scripts. (`home/dot_config/macos/run_onchange_darwin-defaults.sh.tmpl` stays a script: it has logic, dicts and `killall`s.) The file is `domain = "..."` plus a `[values]` table:

- **listed** `"key" = value`: managed, set by apply. Values: strings (`"…"` or `'…'`), bools, ints, floats, one-line arrays of those, `{ data = "<hex>" }` for raw bytes, `{}` for an empty dict ("no shortcut" for a MASShortcut-style key; a dict the app fills in shows as drift, and only `{}` can be written back)
- **`"key" = { unset = true }`**: managed, deleted by apply
- **not listed**: ignored (window frames, runtime toggles, app state)

A value that is one blob holding many settings with churning ids (Antinote's `keyboardShortcuts`) stays out of the TOML. Instead a `run_after_` script patches only the managed fields: `.chezmoi-hooks/antinote-shortcuts.py` quits the app, writes the blob, relaunches it and checks the value held.

Use `<app>.toml.tmpl` only for values that differ per machine; a template that renders empty means "not on this machine" (e.g. `keepingyouawake`, work only). Keep the rest of the app in a plain file (`cleanshotx.toml` + `cleanshotx-paths.toml.tmpl`): `chezmoi re-add` never writes into templates. Floats compare at 32-bit precision, because that's what `defaults write -float` stores.

The target `~/.local/state/dotfiles/defaults/<app>.toml` holds the **live** values, not the desired ones: `.chezmoi-hooks/defaults-sync.py snapshot` rewrites it from the plist before every chezmoi command (`hooks.read-source-state.pre`). So `chezmoi diff`/`status` show settings changed in the app, `chezmoi re-add <target>` takes them into the source, and `run_after_zz-apply-defaults.sh` pushes the deployed file into the plist. A setting changed in the app makes apply ask "has changed since chezmoi last wrote it?" like any edited file; without a TTY it stops there. Show the user `chezmoi diff` and let them choose re-add or overwrite. Never `--force`. The script is `zz-` because chezmoi ran an earlier-sorting `run_after_` script before writing the TOML beside it.

## Linear → T3 Code thread

Linear's "Work on issue → Custom script" runs `,linear-start` via `home/dot_linear/coding-tools.json.tmpl` (deploys to `~/.linear/coding-tools.json`). It resolves the repo and runs `t3 thread start --worktree origin/<default> --branch <issue branch>` in the repo's T3 Code project (adding one if T3 has none: at the repo root, or for a bare-layout repo at the default branch's worktree, since T3 refuses a root that only holds worktrees), with the Linear prompt as the message, verbatim (instructions go in Linear's template; just the issue ID if it's empty), then opens the thread in the desktop app (`t3code://threads/...`). Threads start on `claude-opus-5-5` unless `--model` or `LINEAR_START_MODEL` says otherwise, because these projects have no default model and `thread start` refuses without one. T3 makes the worktree in its own worktrees folder, not worktrunk's layout. Re-running for the same issue opens the existing thread: the one the last successful run logged, else one whose title starts with the issue ID (threads from before titles dropped it). Titles carry no issue ID, since the linked issue shows the key: T3 generates one from the message (`--generate-title`), with the branch slug as a placeholder. The T3 desktop app must be running. Linear wraps the script in a `linear-terminal-*.command` and opens it in the terminal picked in Linear's settings; set that to **System default** so CommandRouter gets it and runs it with no terminal.

- **From T3 instead of Linear:** the `/linear-start <ID> [--repo <path>] [extra]` skill (`home/dot_claude/skills/exact_linear-start/`) does the same job through T3's MCP tools instead of this script, so the work lands in one thread: it fetches the issue through the Linear MCP, renders the start prompt (`prompt.md`, Linear's template, with the issue left for the working thread to read through the Linear MCP rather than inlined), and finds the repo from the same maps. It asks when the team map and the thread's repo disagree. A fresh thread already in the issue's project, with a clean worktree, is reused (its branch renamed to the issue branch, or handed into a worktree, linked to the issue, given the prompt); otherwise it reopens the issue's existing thread or launches a worktree thread with the prompt, links the issue, frees its own empty worktree branch and settles itself if it was fresh. `prompt.md` is now the source of the start prompt.
- **Worktrunk hooks:** T3 has one global worktree folder and no create command, so `wt` never makes these worktrees. Each git project in T3 carries a script `t3-worktree-hooks` with "run on worktree create", which runs wt's `pre-start`, `post-start` and `post-switch` hooks and `mise trust` in the new worktree (`async: false`, so the agent waits for it). Projects live in T3, not here. When the repo has no project, `,linear-start` adds one with `t3 project add` and, since the CLI can't set scripts, starts a short Haiku thread in the no-project scratch space that attaches the script through its T3 MCP tools (`--wait --output-schema`, ~a few seconds, once per repo), which settles itself on success. If that fails, the project still works without hooks and a `noti` says to add the script by hand (Project settings → scripts).
- **Issue link:** after opening a new thread, a short Haiku thread (`,linear-start: link <ID>`) in the scratch space calls `link_issue` on it (the CLI has no link command), so T3 shows the issue in the sidebar; it settles itself on success, and a failure only `noti`s.
- **Repo resolution order:** `--repo`, `LINEAR_WORK_DIR` if it's inside a repo, picks remembered in `~/.local/state/linear-start/repos.toml`, the hand-written map `home/dot_config/linear-start/repos.toml` (`[projects]` beats `[teams]`), then a picker: fzf in a terminal, a macOS list dialog when Linear runs it with no TTY.
- **State lives in XDG state:** `~/.local/state/linear-start/` holds `log.jsonl` (one line per run) and the remembered picks. Failures also go to `noti`.
- **`--dry-run`** prints the resolved repo, T3 project path, base, branch, title and message without creating anything.
- **Workbench (local coding worker):** the worker (`~/Applications/Linear Coding Worker.app`) makes its own worktrees under `~/.linear/local-coding-worker/worktrees/`. Its settings live in `~/.linear/local-coding-worker/config.json`, which the app owns. `home/dot_linear/private_local-coding-worker/modify_private_config.json` sets two keys: `targets.claude.configDir` to the `moov-team` profile (the worker turns it into `CLAUDE_CONFIG_DIR`, so workbench sessions run on the Team seat with that profile's settings and hooks), and adds `~/dev/moov` to `vcs.knownCheckouts` (the worker looks one level down for `.git`/`.jj`, so new checkouts start from the local repo instead of a fresh clone). It's moov-only, and ignored until the worker has written the file.
  - `openWorktree` in `coding-tools.json` is the workbench's **Open in → Custom script**, which only runs when you click it. It runs `,linear-open-worktree`, which shows a Rex session in the worktree, labelled with the issue ID, in the background (`"terminal": false`). Open in app is a fixed list in Linear (no Neovide); open in terminal is picked in the app (Rex is on the list).
  - The worker's own setup hook, `.linear/worktrees.json` (`setup`/`refresh`/`teardown`) plus `.worktreeinclude`, is read only from the repo's committed tree, and only once the repo is trusted; there's no user-level override. So worktrunk hooks run from the Claude `SessionStart` hook `claude-linear-worktree-setup` instead: the worker starts Claude with default setting sources on the `configDir` profile (every profile gets the generated hooks), and the hook runs `t3-worktree-hooks` once per worker worktree (marker in its git dir, log in `~/.local/state/linear-worktree-setup/`). Codex sessions there get no wt hooks.
- **Multiplexer choice** (other launchers, not Linear): `preferred-mux` prints the first usable of `$PREFERRED_MUX` (default `rex tmux`).
- **CommandRouter** (`command-file-router`) handles `.command` files from Linear's built-in tools separately. It opens each one in a new Rex session (else a tmux window), and never parses the file beyond its `cd` line, except to spot a `,linear-start` wrapper, which it runs itself in the foreground with no terminal (output in `~/.local/state/command-router/linear-start.log`). A detached child would die when the CommandRouter droplet quits.
- **`rex-open <label|session_id> [dir]`** shows a Rex session (creating it in `dir` if missing) and raises Rex; switching the app to the session needs Rex's Remote Control on.

## Key Conventions

- Prefer standalone scripts in `home/dot_local/bin/` over shell functions (unless the command must modify shell state)
- Env vars and PATH shared by zsh and bash live in `home/dot_config/shell/{env,path}.sh` (POSIX sh). zsh sources them from `.zshenv`/`.zprofile`; `dot_bashrc` sources them for bash, which Claude Code uses as its shell via `CLAUDE_CODE_SHELL`. Don't add exports to the zsh files directly
- Use `run_onchange_` scripts for auto-reload on config changes
- Store reusable data in `home/.chezmoidata/` or `data/`
- Use chezmoi template syntax (`{{ .variable }}`) for platform-specific configs
