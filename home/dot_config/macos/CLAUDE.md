# macOS System Settings

This directory holds chezmoi-managed settings that aren't tied to a specific
app — system-wide `defaults` writes, symbolic-hotkey overrides, and other
macOS-level state. Nothing here deploys to `~/.config/macos/`; the directory
is purely a chezmoi source location, and `run_onchange_*` scripts execute on
apply.

## Files

| File | Purpose |
|------|---------|
| `run_onchange_darwin-defaults.sh.tmpl` | Mathiasbynens-style system defaults (Finder, Dock, Safari, etc.) |
| `run_onchange_after_set-hotkeys.sh.tmpl` | Runs `macos-hotkeys-guard` on apply (re-fires on list edits and OS updates) |
| `run_after_screen-lock-delay.sh.tmpl` | Personal Macs: checks the password-after-screen-saver delay (`sysadminctl -screenLock`, 5 min), prompts on a TTY when wrong |

## Symbolic hotkeys — adding/changing entries

Settings live in `~/Library/Preferences/com.apple.symbolichotkeys.plist` and
are keyed by stable but undocumented numeric IDs. **The one list of overrides
is the `hotkeys` array in `home/dot_local/bin/executable_macos-hotkeys-guard`**
(path from the repo root). Shortcuts covered: Mission Control, Spaces, input
sources, Spotlight and screenshots.

```bash
"34"                  # only clear the enabled bit
"64 32 49 1048576"    # also pin the binding
# id char keycode modifier-mask (char 65535 = "any")
```

### Modifier mask cheatsheet

Bit-OR these to combine:

| Modifier | Value      | Bit  |
|----------|------------|------|
| shift    | 131072     | 1<<17 |
| ctrl     | 262144     | 1<<18 |
| opt      | 524288     | 1<<19 |
| cmd      | 1048576    | 1<<20 |
| fn / Fn-key flag | 8388608 | 1<<23 |

Common combinations seen in this script:
- `262144`   = ctrl
- `524288`   = opt
- `786432`   = opt+ctrl
- `1048576`  = cmd
- `1572864`  = cmd+opt
- `8650752`  = fn+ctrl (used by F-key and arrow-key bindings)

### Common symbolic hotkey IDs

| ID | Default binding | Action |
|----|-----------------|--------|
| 32 | ctrl+↑ | Mission Control: All windows |
| 33 | ctrl+↓ | Mission Control: App Exposé |
| 34 | — | Show Desktop |
| 35 | — | Dashboard |
| 60 | ctrl+space | Select previous input source |
| 61 | opt+ctrl+space | Select next input source |
| 64 | cmd+space | Show Spotlight search |
| 65 | cmd+opt+space | Show Spotlight window |
| 79 | ctrl+← | Move focus to Space Left |
| 81 | ctrl+→ | Move focus to Space Right |
| 118 | ctrl+1 | Switch to Desktop 1 |
| 119 | ctrl+2 | Switch to Desktop 2 |
| 160 | — | Launchpad |
| 175 | — | Show Notification Center |
| 179 | cmd+ctrl+space | Emoji & Symbols |
| 28 | cmd+shift+3 | Save screen to file |
| 29 | ctrl+cmd+shift+3 | Copy screen |
| 30 | cmd+shift+4 | Save area to file |
| 31 | ctrl+cmd+shift+4 | Copy area |
| 184 | cmd+shift+5 | Screenshot capture menu |
| 261 | cmd+shift+6 | Ask Siri about selected area |
| 263 | cmd+shift+space | Ask Siri about active window |
| 98 | cmd+shift+/ | Show Help menu |

A fuller community-maintained reference lives at [rderik's macOS hotkey list](https://gist.github.com/rderik/8003d8f02f4569e44dc0bb22a30be6f8).

### Finding the binding for a hotkey you set in the UI

1. Open System Settings → Keyboard → Keyboard Shortcuts.
2. Toggle or set the shortcut.
3. Inspect the result:

   ```bash
   defaults read com.apple.symbolichotkeys AppleSymbolicHotKeys
   ```

4. Copy the `parameters` tuple into a `hotkeys` entry in the guard.

A shortcut still on its default has no entry in the plist: macOS writes one
only once it's changed, so `,doctor-keybinds` can't see default-on shortcuts
(macOS 27's Ask Siri pair, 261/263, was found this way). Toggle it off and on
in the UI to make it show up, then diff. The guard writes a missing id with its
pinned binding, so list new ids with their `parameters`.

## Re-running after macOS upgrades

macOS upgrades silently re-enable some of these shortcuts, most painfully
`ctrl+space` (ID 60). Two layers re-disable them:

- **On login:** the `com.acjackman.macos-hotkeys-guard` LaunchAgent runs the
  guard with `--notify` (logs to `~/.local/state/macos-hotkeys-guard/`, `noti`
  when it acts), so the first session after an update is fixed with no apply.
- **On apply:** `set-hotkeys.sh.tmpl` embeds the guard's hash and the OS version
  (`sw_vers` product + build), so it re-fires on list edits and after every
  update. Keep those marker lines in place.

## Applying

`/apply` will re-fire both scripts when their content changes. The guard
runs the private `activateSettings -u` to push the plist into the live
session, and the apply script flushes `cfprefsd`, so most changes take effect without a logout.
If a shortcut is still captured afterwards, log out + back in.

SetShot (in `Brewfile-base`) snapshots settings, so a diff taken before and
after an OS update shows what the update reset.
