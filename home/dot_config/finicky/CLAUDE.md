# Finicky Config

Routing logic lives in `buildConfig.js`; per-machine values (default browser and profile, moov-only routes) come from `extras.json.tmpl`. On moov machines unmatched links default to the Chrome `Moov` profile, elsewhere to `Person 1`. With `default_browser` set to `Ardia`, no profile is set and the moov-only Chrome routes are off: Finicky drops `profile` for browsers it doesn't know, so Ardia's own rules pick it (`dot_config/ardia/CLAUDE.md`, Link routing).

## Debugging a link that went to the wrong place

Read the log before guessing. Each Finicky launch writes a JSON log to `~/.local/state/finicky/logs/` (`logRequests: true`; Finicky hardcodes `~/Library/Logs/Finicky`, which is a symlink there). Per link: `URL received`, then `Starting browser` with the browser and profile it picked.

- **Config failed to load:** an `"level":"ERROR"` line with `Fatal error`. The app window shows this as "can't find a config file". A clean load ends in `Listening for events`.
- **Check a config without the running app:** `/Applications/Finicky.app/Contents/MacOS/Finicky -dry-run -config ~/.config/finicky/finicky.js` prints the same log to stdout and opens nothing.
- **Config schema:** `/Applications/Finicky.app/Contents/Resources/finicky.d.ts` (options, handler and browser shapes for the installed version).

## Stale config cache

Finicky reuses its bundled config (`~/Library/Caches/Finicky/config_cache_*.json`) until `finicky.js`'s mtime changes; edits to the files it imports (`buildConfig.js`, `extras.json`) don't count, and a restart alone reloads the old bundle. `run_onchange_after_restart-finicky.sh.tmpl` touches `finicky.js`, restarts the app, then reads the new log and prints `✓ Finicky loaded config` or the error lines. By hand: `touch ~/.config/finicky/finicky.js`, then quit and reopen Finicky.

## Apply and test

- Apply the directory (`chezmoi apply ~/.config/finicky`) so the restart script runs. `open` and `osascript` are blocked in the agent sandbox, so the restart needs an unsandboxed run.
- `mise run test` runs `tests/finicky/`, which replays Finicky 4.2.2's URL pipeline against every fixture variant. Add a case there for each routing change. Finicky runs the config in goja: use numbered capture groups, and return a string or URL from rewriters.

## Log directory symlink

`private_Library/private_Logs/run_once_before_migrate-finicky-logs.sh.tmpl` creates the symlink itself, moving any existing logs across first. Keep it as a script: a chezmoi `symlink_` entry replaces the real directory, deleting its logs, before that script can move them.
