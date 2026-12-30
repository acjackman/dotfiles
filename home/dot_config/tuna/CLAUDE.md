# Tuna Config

Tuna (https://tunaformac.com) reads `~/.config/tuna/config.toml`. chezmoi
owns this file's data: the source is `dot_config/tuna/modify_config.toml`, a
modify template that assembles three TOML fragments from
`.chezmoitemplates/tuna/` (via `tuna/config`) and compares them to the live
file as parsed TOML, not text (see "Order and layout are Tuna's").

## Layout

    .chezmoitemplates/tuna/
    ├── catalogs              ← raw [catalogs] + [[catalogs.globalScopes]]
    ├── bindings              ← raw [[comboMode.bindings]] section
    ├── settings              ← raw [hotkeys.*] + [[hotkeys.custom]] + [settings]
    └── config                ← joins the three; shared by the modify template and the backup guard

    dot_config/tuna/
    ├── modify_config.toml                       ← deploys to ~/.config/tuna/config.toml
    ├── shims/                                   ← brain-* executables, deploys to ~/.config/tuna/shims/
    └── run_onchange_after_restart-tuna.sh.tmpl  ← restarts Tuna + writes ConfigSync plist keys on fragment changes

## Workflow

**Edit catalogs:** modify `.chezmoitemplates/tuna/catalogs` then `/apply`.
**Edit bindings:** modify `.chezmoitemplates/tuna/bindings` then `/apply`.
**Edit hotkeys/theme/clipboard hotkey:** modify `.chezmoitemplates/tuna/settings`.

## Project keys (generated)

`home/.chezmoidata/projects.yaml` lists per-host projects (`common` plus a
section per extra, merged by `.chezmoitemplates/projects`). The `bindings`
fragment loops over them twice: `t <key>` → `rex-open <name> <path>` (Rex
session) and `e <key>` → `,t3-open <path>` (new T3 Code thread draft, adding
the project if T3 has none). `e e` activates T3, `e n` opens a draft with no
project. Add a project in the data file, not here. Keys stay semantic across
groups: `d` dotfiles, `i` infra, `enter` brain, `space` XO, `n` new.

## Search, apps and files keys

- `space` opens Tuna's search through a `route` destination (`type = 'search'`),
  same as the activate hotkey.
- `a` browses all installed apps: `tuna.common-actions/browse` on
  `tuna.applications/applications.browse`.
- `f <key>` browses a folder: `tuna.common-actions/browse` on a `path:<absolute path>`
  subject. `f b`/`f m` need the box/media shares mounted.
- `v` is voice (SuperWhisper): `v v` records, `v m` changes mode.

## Per-machine manual setup

A few pieces of state aren't reachable from dotfiles. Do these once on every
new Mac after the first `chezmoi apply`:

- **Launch at Login** — toggle on inside Tuna's preferences. Tuna uses
  `SMAppService.mainApp`, which can only be flipped by Tuna's own code;
  there's no public CLI or AppleScript path to register it externally.
- **Accessibility / Input Monitoring** — grant in System Settings → Privacy
  & Security. Required for global hotkeys to fire.

The Spotlight `cmd+space` conflict is handled automatically by
`dot_config/macos/run_onchange_after_set-hotkeys.sh.tmpl`.

## Drift detection (UI-driven changes)

Because chezmoi owns the deployed file, anything Tuna writes that diverges
from the templates shows up as `chezmoi diff` — and would be silently
discarded by the next `chezmoi apply`. Two guards cover that:

- **`,doctor-tuna`** reports staleness on two independent signals: the
  installed Tuna version vs `tuna_synced_version` in `.chezmoidata.yaml`
  (the early warning — Tuna does not rewrite the file until something makes
  it save, so the version moves first), and the deployed file vs what chezmoi
  would write (the drift that actually gets reverted). It reports only, never
  fixes: re-syncing is a per-hunk judgement call about which side is
  authoritative. **Bump `tuna_synced_version` whenever you re-sync.**
- **`run_before_backup-tuna-config.sh.tmpl`** (renders empty, so never runs,
  unless the deployed data differs from the fragments) snapshots the deployed file into
  `~/.local/state/dotfiles/replaced/tuna/` before any apply can overwrite it, so
  a stale source is never lossy. It keeps one backup per distinct deployed
  content, so repeated applies don't litter. It is `run_before_` rather than
  `run_onchange_` because the drift originates in the app, not in the source
  — there is no source-side change to hang a hash off.

To backport a UI change into source:

```sh
chezmoi diff dot_config/tuna             # see what differs
chezmoi merge ~/.config/tuna/config.toml # interactive 3-way merge
# …then split the merged content back into the bindings/settings fragments.
```

Or just inspect the diff and hand-edit the right fragment.

## Binding format

Every binding is `id` + optional `key`/`label`/`iconPath` + a `destination`
table. Ids must be unique across the whole tree, including inside groups.

**Group** — nests further bindings:

```toml
[[comboMode.bindings]]
id = 'UUID'
key = 'u'
label = 'UI Tweaks'

    [comboMode.bindings.destination]
    type = 'group'

    [[comboMode.bindings.destination.bindings]]
    # …children, each nesting one level deeper
```

**Open an app / run a shell command** — a `command` destination wrapping a
saved command:

```toml
    [comboMode.bindings.destination]
    type = 'command'

        [comboMode.bindings.destination.command]
        actionIdentifier = 'tuna.common-actions/open'
        behavior = 'run'
        presentation = 'automatic'
        subjectIdentifiers = [ 'tuna.applications//Applications/Ghostty.app' ]
        type = 'savedCommand'
```

| Action kind   | `subjectIdentifiers` entry                    | `actionIdentifier`                             |
|---------------|-----------------------------------------------|------------------------------------------------|
| Open an app   | `tuna.applications/<absolute path>`           | `tuna.common-actions/open`                     |
| Shell command | `text:<command line>`                         | `tuna.common-actions/run-text-as-shell-command` |

App subjects are catalog-scoped, so the identifier contains a double slash:
`tuna.applications/` + `/Applications/Ghostty.app`.

**Open a URL** — *not* a command; its own destination type:

```toml
    [comboMode.bindings.destination]
    type = 'url'

        [comboMode.bindings.destination.url]
        relative = 'hammerspoon://rotate-wallpapers'
```

There is also a `route` type for Tuna's internal screens; let the UI generate
those. In general the easiest way to author a new binding is still to add it
through Tuna's Combo Mode editor, then copy the stanza out of
`~/.config/tuna/config.toml` into the fragment.

## Catalogs

`[catalogs]` carries three arrays — `globalScopes`, `searchPriorities`,
`sortOrders`. `globalScopes` holds one `catalogIdentifier` + `scope.kind`
entry per catalog kept out of global search (`camera-preview.commands`,
`tuna.emoji`; Tuna 0.116 drops `tuna.commands`/`tuna.effects` entries on load); `searchPriorities` and `sortOrders` are empty. Older configs wrote `globalScopes` entries
shaped `catalogIdentifier` + `mode` + `selectedItemKeys` to keep catalogs out
of global search. That shape is dead: `selectedItemKeys` no longer exists in
the app at all, `mode` is rejected, and leaving them in place fails the whole
migration with `UnknownLegacyConfigurationFieldError`.

Previously excluded (`mode = 'none'`), with their modern catalog ids:

| Legacy identifier              | Modern id      |
|--------------------------------|----------------|
| `Tuna.EffectsCatalog`          | `tuna.effects` |
| `TunaEmoji.EmojiCatalog`       | `tuna.emoji`   |
| `TunaSystem.AllWindowsCatalog` | `tuna.windows` |

To restore those exclusions, set the global-search scope for the three
catalogs in Tuna's settings, then copy the `[catalogs]` block Tuna writes back
into `.chezmoitemplates/tuna/catalogs`.

## Smart links live in the plist, not config.toml

As of Tuna 0.98 `[[smartLinks.entries]]` is **not** config.toml state. Tuna
migrated the entries into its preferences plist as a single JSON blob under
`SmartLinks.entries`, and now strips the TOML table when it rewrites the file.
The fragments carried seven stale entries until 2026-09-15; all seven survived
the migration intact, so nothing was lost by dropping them.

Do not manage them from here. Each entry carries `id`, `createdAt` and
`updatedAt`, so the blob churns on every UI edit, and the seven defaults match
what a fresh install writes anyway. To read the current set:

```sh
python3 -c "import plistlib,json,os,pathlib;\
d=plistlib.loads(pathlib.Path(os.path.expanduser(
  '~/Library/Preferences/com.brnbw.Tuna.plist')).read_bytes());\
print(json.dumps(json.loads(d['SmartLinks.entries']),indent=2))"
```

## Order and layout are Tuna's

Tuna rewrites `config.toml` from its in-memory state (on quit, on UI edits,
after a migration), in its own key and table order, with its own indentation,
and with comments stripped. The modify template compares the live file and the
fragments as data (`fromToml | toJson`: table keys sorted, array order kept),
so none of that is drift: when the data matches, chezmoi keeps Tuna's file
byte for byte. When it differs, chezmoi writes the fragments as they are, and
Tuna reformats them on its next save.

So the fragments can be in whatever order reads best (keep related keys
together), and TOML comments in them are fine; they just won't survive in the
deployed file. What still counts: every key and value, and the order of
entries in an array (bindings, scopes, sort orders). Note there is no
`schemaVersion` key: Tuna removes it once a config is on the current schema.

To re-sync the fragments after a UI change, split the deployed file back into
the three fragments at the `[[comboMode.bindings]]` and `[hotkeys.` boundaries,
re-escaping `{{input}}` in the smart-link templates as `{{ "{{input}}" }}` so
chezmoi doesn't eat it.

**Strip `id` keys when re-syncing.** Tuna persists exactly one id — the
`[[hotkeys.custom]]` one. Combo-binding and `[[smartLinks.entries]]` ids are
regenerated on load and dropped when Tuna rewrites the file, so any that
survive in the fragments are data the live file lacks: permanent
`chezmoi diff` noise. Leaf
binding ids are UUIDv5 (content-derived), which is why Tuna can recompute
them. The uniqueness rule under "Binding format" is an *authoring* constraint
— hand-written duplicates fail the schema-4 migration — not a claim that Tuna
stores them. (Fixed 2026-08-13: 46 such ids had been carried in since the
schemaVersion 4 migration and never matched Tuna's output.)

### Schema history

Tuna ≤ schemaVersion 1 used a flat `[[comboMode.bindings.children]]` tree with
a single `url = 'tuna://run/<type>.<double-encoded>/<action label>'` per leaf.
schemaVersion 4 replaced `children` with `destination`. Tuna's migrator cannot
read the old shape — it fails with `Unknown keys: children` and **silently
drops every leaf binding**, leaving the group shells behind. If that happens
again, Tuna writes a timestamped `config.toml.backup-*` next to the config
before rewriting it.

## Restart behavior

Tuna doesn't watch its own config file. The
`run_onchange_after_restart-tuna.sh.tmpl` script computes a hash of both
fragments at chezmoi-template time and re-runs whenever either changes,
quitting + relaunching Tuna so new bindings/hotkeys take effect.

While Tuna is stopped, the same script also writes
`com.brnbw.Tuna.ConfigSyncCustomFolderPath` and `ConfigSyncUsesCustomFolder`
so Tuna reads `~/.config/tuna/config.toml` instead of its default
Application Support location. Those keys live in the plist, not the
config.toml, so a fresh machine would otherwise ignore the deployed config.
