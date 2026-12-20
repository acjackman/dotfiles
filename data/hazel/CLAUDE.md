# Hazel rules

One TOML file per folder Hazel watches. `home/dot_config/hazel/run_onchange_after_hazel-rules.sh.tmpl` runs `hazel-rules apply` (`home/dot_local/bin/executable_hazel-rules`) when a file here changes. That writes each folder's Rule Sync file (`~/.config/hazel/<Folder>.hazelrules` by default), and Hazel reloads it within a few seconds. The sync file never leaves the machine: chezmoi is the sync, so each machine's file holds only its own rules.

## Format

- Top level: `folder`, optional `sync_file`, optional `hosts` (chezmoi `hostname`) and `extras` (chezmoi `extras`). A folder file whose filter leaves this machine out is skipped.
- `[[rule]]`: `id` (Hazel's rule id; `decode` merges by it), `name`, optional `hosts`/`extras` narrowing the folder's, `note`, `match`, `conditions`, `actions`.
- A condition or action the script has no readable form for comes out as `{ class = "...", raw = "<base64 archive>" }`, lossless but not hand-editable. A whole rule can come out as `raw` the same way.
- Readable forms exist only for shapes decoded from real Hazel files (`dateAdded` `not_in_last`, `move` with `throw_away_dupes`/`replace_existing`/`keep_folder_structure`, `label`, `match = "all"`). To use a new kind of condition or action, make it in Hazel's UI, then `hazel-rules decode`; add a readable form to the script once its shape is known.
- `decode` rewrites the file, so comments are lost: explanations go in a rule's `note`.

## Workflow

- **Edit here, then apply.** `apply` backs up a sync file Hazel changed since the last write to `~/.local/state/dotfiles/replaced/hazel/` before overwriting it.
- **Edited in Hazel's UI:** `hazel-rules decode` takes this machine's rules back into the TOML. Other machines' rules and each rule's `hosts`/`extras` stay; a new rule gets `hosts = [this machine]` (none when the folder is already this machine's alone); a rule missing from Hazel is kept and reported, since "deleted everywhere" and "not on this machine" look the same.
- **New folder:** add it in Hazel, turn on Rule Sync (folder → gear → Rule Sync Options) to `~/.config/hazel/<Folder>.hazelrules`, then `hazel-rules decode --folder <path>` creates its TOML. Both Hazel steps are UI-only.
- **Check:** `,doctor-hazel`.

## Gotchas

- Hazel adds a rule that arrives through sync **disabled**. `apply` switches on the rules it adds through AppleScript, so Hazel must be open; it exits 1 and says so when it isn't.
- Sync file layout: `HZLR`, uint32 BE format version (27), sha256 of the body, then a binary NSKeyedArchiver plist. Hazel rejects a file with a bad checksum or archive with a "Could not sync rules" dialog.
- The archiver must keep each value inline or as its own object exactly as Hazel wrote it (`NS.string` is inline). Moving one changed nothing visible in Python and still made Hazel reject the file.
- Hazel stores an unticked option as `false` or `0`; comparisons treat them alike, and `apply` leaves Hazel's file alone when only that differs.
- A move target is stored as a path; Hazel rebuilds the machine-local inode id and bookmark itself. `apply` keeps Hazel's existing ones when the path is unchanged.
- Trash settings (age and size limits) are plain preferences in `home/dot_local/state/dotfiles/defaults/hazel.toml`, not rules.
