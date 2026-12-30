# Ardia Config

Ardia (browser, `ardia-browser/tap/ardia` in `Brewfile-base`) reads `~/.config/ardia/` dotfiles-style: it loads `config.json` at launch and on every change, and **never writes it**. So these files are plain chezmoi files, with no reload script and no replaced-copy backup.

## Managed here

- `config.json.tmpl`: `theme` (a name from `themes/`, or `null`) and `settings` (keys `ardia config list` shows; `shortcuts.<command id>` for keyboard shortcuts, as `cmd+shift+s`). It's a template, so `chezmoi re-add` can't take changes back: try a value with `ardia config set KEY VALUE` on the deployed file, then copy it into the source by hand. `ardia config check` validates it.
  - **Laptop vs desktop** (`includeTemplate "chassisType" .`): memory settings differ. Desktop (Mac Studio) frees memory gently (`memorySaverMode: moderate`, profiles unload after `1h`). Laptops use the defaults for these (`balanced`, `15m`) and turn on Battery Saver whenever unplugged (`batterySaverWhen: unplugged`, default `lowBattery`). Everything else is shared.
- `hooks.json`: `{ "hooks": [...] }`, see `ardia hooks --help`. Put the programs a hook `run`s in `home/dot_local/bin/`. Hooks only fire while `ardia hooks run` is alive; `ardia hooks install` adds a LaunchAgent (`dev.ardia.hooks`) for that, not managed here yet. Rules that route links or run decide programs also need approval in Ardia's Settings › Advanced › Automation.

Anything added through the CLI to the deployed copy shows up in `chezmoi diff`/`status`.

## Link routing (Air Traffic Control)

`run_after_sync-ardia-routes.py.tmpl` syncs `[data.ardia_routes]` from the **machine-local** chezmoi config (`"<profile name>" = ["host", ...]`) into Ardia's routing rules, which live in its data dir, not `config.json`. A route is a host (subdomains included) or `{ contains = "text" }`. Each listed profile is created if missing; the script owns that profile's any-app `site` and `contains` rules (adds missing, removes unlisted) and leaves other rules alone. Dropping a profile from the data leaves its rules in place: remove them with `ardia call airTraffic.removeRule`. It needs Ardia running (skips with a notice otherwise; re-apply `~/.config/ardia`).

- **Work routes:** on a moov machine whose `default_browser` is `Ardia`, the template adds AWS console and sign-in → `SU`, YouTube and personal Claude OAuth → `Personal`, and sends every other link to `Moov` (the default profile, renamed by hand). Finicky stays the macOS default browser and does the rewrites and app handoffs; it can't pick an Ardia profile, so it runs `open -a Ardia URL` and these rules choose. Keep them in step with the Chrome routes in `dot_config/finicky/extras.json.tmpl`.
- **Check a route** without opening it: `ardia call airTraffic.test --params '{"url":"https://youtu.be/x"}' --json`.
- **Extensions:** a new profile starts with only Ardia's built-in uBlock Origin. The script installs and pins `EXTENSIONS` (1Password) in every routed profile. Ardia has no silent install: it opens the Web Store page and you click Add, so a missing one reopens on each apply until it's there.
- **The host lists are private** (which banks you use, say): keep them out of the repo, and don't print them. The script reports counts only. Don't `chezmoi cat` the script.
- **Profiles, not containers:** rules can't target a container yet ([#17578](https://github.com/ardia-browser/ardia/issues/17578)), so separate sign-ins that need routing get their own profile.
- Rules are built for links from other apps (Finicky included). Routing links clicked and addresses typed inside Ardia is still an open request ([#2012](https://github.com/ardia-browser/ardia/issues/2012)), so test before relying on it there.

## Google Meet

Meet links still open in a Chrome app window (Finicky → `OpenMeetInChrome.app`, built by `run_onchange_after_install-meet-chrome-handler.sh.tmpl`). The plan is to move them to Meet installed as an Ardia app (File › Install Page as App), with Finicky still choosing where Meet links go. Waiting on (checked 2026-12-29, app 0.2.53):

- [#8344](https://github.com/ardia-browser/ardia/issues/8344): the share button does nothing in an installed app. This is the blocker, confirmed on the moov MacBook. Little Ardia windows have the same bug ([#18903](https://github.com/ardia-browser/ardia/issues/18903)); sharing from a normal Ardia tab works (confirmed there too).
- [#6460](https://github.com/ardia-browser/ardia/issues/6460): Meet never connects over a corporate VPN, in any Ardia window. Not a blocker here: Meet connects with Twingate on, though Twingate only tunnels its own resources, so a full-tunnel VPN could still hit it.

Don't route Meet to a regular Ardia window in the meantime, even though sharing works there: other links could land in the meeting window. Meet stays in Chrome until a dedicated app works.

Then, once #8344 closes: retest sharing in the installed app (already installed on the moov MacBook), check that opening a meeting URL with the installed app lands in that meeting, and point `meet_app_path` in `dot_config/finicky/extras.json.tmpl` at it.

## Device sync

Personal Macs sync through Ardia's own sync (Settings › General › Sync): sealed files in `iCloud Drive › Ardia Sync`, keyed by a 24-word recovery phrase kept in 1Password. Set up first on Odin; other Macs join with the phrase. Work Macs use a different iCloud account, so they never see this folder. All profiles sync, Banking included. Setup is UI-only (folder choice and phrase); `ardia call sync.status` shows what's on.

**Passwords never sync through Ardia:** 1Password holds them. What Syncs is kept per Mac and can't be changed while sync is off, so `run_after_sync-ardia-types.sh.tmpl` turns the passwords kind off on each apply once sync is on (a no-op until then, and when Ardia isn't running). Re-apply `~/.config/ardia` after setting sync up on a Mac.

What lives where (Ardia's `packages/sync/sync.md`; `ardia call settings.schema --json` says which settings sync):

- **Sync:** bookmarks, 90 days of history, pinned tabs and groups (so the Homelab pins), Web Store extensions, profiles (name, colour, icon, theme, which profile shares whose data), and settings marked synced.
- **chezmoi:** `config.json`, `themes/`, `hooks.json`, `plugins/`. The file wins: Ardia applies it at launch and on every change, and that change then syncs out like a Settings edit. A value synced in from another Mac lasts until the next launch or file change; sync arrivals don't re-read the file, so Macs with different files can't ping-pong. The laptop/desktop memory keys (`memorySaver*`, `unloadProfilesAfter`, `batterySaverWhen`, `loadProfilesWhenOpened`) are not synced, so the chassis split holds.
- **Neither, so per Mac:** Air Traffic Control rules (the routes script and each Mac's local `ardia_routes`), containers (pins carry none), cookies (sign in to sites on each Mac), userscripts, site notes, unpacked extensions, extension data.

A setting changed in the Settings window and not set in `config.json` now spreads to the other Macs on its own, so capturing it into `config.json` stops being urgent. It's still how the setting reaches a new or work Mac.

## Not tracked as diffs

New files in `themes/` or `plugins/` do **not** show in `chezmoi diff`, since chezmoi ignores unmanaged files. Check with `chezmoi unmanaged ~/.config/ardia` and `chezmoi add` what should be kept (a theme as `themes/<name>.json`, one of your own plugins as `plugins/<name>/`). Don't make these dirs (or `ardia/`) `exact_`: apply would delete anything not in the source without asking, including `plugins/cli/`.

## Never add

- `plugins/cli/`: the CLI's own binaries (`~/.local/bin/ardia` links into the app's copy), installed and updated by Ardia.
- `~/Library/Application Support/com.ardia.browser/`: the browser profile (cookies, logins, history), installed userscripts, plugin storage.
- Site notes (`ardia notes`, `<data dir>/Notes/`): private per-site notes, not for this public repo.
- The `com.ardia.browser` defaults domain: only update timestamps and window frame, nothing worth a defaults TOML.

## Gaps

- **Settings changed in Ardia's own Settings window** land in `.settings` of `<data dir>/session.json`, not `config.json`, so they never show as drift. `.settingsMeta.chosen` in the same file lists the keys you've changed from their defaults: diff those against `config.json` to find what to capture (skip `copyUrlHintsShown`, a UI hint counter). Session shortcuts look like `["s","shift","command"]`; write them as `cmd+shift+s`.
- **Allowed values without the schema:** the app binary holds the validation messages (`strings /Applications/Ardia.app/Contents/MacOS/Ardia | rg 'must be'`).
- **No schema file yet** (2026-12-25, app 0.2.53, CLI 0.11.0): `ardia call settings.schema --json` gives every key, default and whether Ardia Sync carries it, but `ardia config list` reports no `config.schema.json`, so it can't list them, and the `$schema` reference in `config.json` dangles. Once Ardia writes it to `config-schema/` in its data dir and copies it here, leave the schema files unmanaged (the app regenerates them).
- **Userscripts** install into the data dir (`ardia scripts install FILE`), so chezmoi can't deploy them. To manage one: keep its `NAME.user.ts` in the repo and install it from a `run_onchange_` script.
- **Keybinds:** `,doctor-keybinds` has no Ardia source. Add one (see `home/dot_local/share/keybinds/kb/sources/`) once `config.json` sets shortcuts or the schema exposes the defaults.
