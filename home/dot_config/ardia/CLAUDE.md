# Ardia Config

Ardia (browser, `ardia-browser/tap/ardia` in `Brewfile-base`) reads `~/.config/ardia/` dotfiles-style: it loads `config.json` at launch and on every change, and **never writes it**. So these files are plain chezmoi files, with no reload script and no replaced-copy backup.

## Managed here

- `config.json`: `theme` (a name from `themes/`, or `null`) and `settings` (keys `ardia config list` shows; `shortcuts.<command id>` for keyboard shortcuts). Edit with `ardia config set KEY VALUE` on the deployed file, then `chezmoi re-add ~/.config/ardia/config.json`, or edit the source and apply. `ardia config check` validates it.
- `hooks.json`: `{ "hooks": [...] }`, see `ardia hooks --help`. Put the programs a hook `run`s in `home/dot_local/bin/`. Hooks only fire while `ardia hooks run` is alive; `ardia hooks install` adds a LaunchAgent (`dev.ardia.hooks`) for that, not managed here yet. Rules that route links or run decide programs also need approval in Ardia's Settings › Advanced › Automation.

Both start empty on purpose: anything added through the CLI to the deployed copy shows up in `chezmoi diff`/`status`.

## Not tracked as diffs

New files in `themes/` or `plugins/` do **not** show in `chezmoi diff`, since chezmoi ignores unmanaged files. Check with `chezmoi unmanaged ~/.config/ardia` and `chezmoi add` what should be kept (a theme as `themes/<name>.json`, one of your own plugins as `plugins/<name>/`). Don't make these dirs (or `ardia/`) `exact_`: apply would delete anything not in the source without asking, including `plugins/cli/`.

## Never add

- `plugins/cli/`: the CLI's own binaries (`~/.local/bin/ardia` links into the app's copy), installed and updated by Ardia.
- `~/Library/Application Support/com.ardia.browser/`: the browser profile (cookies, logins, history), installed userscripts, plugin storage.
- Site notes (`ardia notes`, `<data dir>/Notes/`): private per-site notes, not for this public repo.
- The `com.ardia.browser` defaults domain: only update timestamps and window frame, nothing worth a defaults TOML.

## Gaps

- **Settings changed in Ardia's own Settings window** may live in the app's data dir, not `config.json`, and then won't show as drift. Prefer `ardia config set` so they land in the file.
- **No schema yet** (2026-12-25, app 0.2.53, CLI 0.11.0): `ardia config list` reports no `config.schema.json`, so it can't list keys or defaults, and the `$schema` reference in `config.json` dangles. Once Ardia writes it to `config-schema/` in its data dir and copies it here, leave the schema files unmanaged (the app regenerates them).
- **Userscripts** install into the data dir (`ardia scripts install FILE`), so chezmoi can't deploy them. To manage one: keep its `NAME.user.ts` in the repo and install it from a `run_onchange_` script.
- **Keybinds:** `,doctor-keybinds` has no Ardia source. Add one (see `home/dot_local/share/keybinds/kb/sources/`) once `config.json` sets shortcuts or the schema exposes the defaults.
