# Codex Config (`~/.config/codex/`)

Codex config is redirected from `~/.codex/` to `~/.config/codex/` via `CODEX_HOME` (set in `zshenv.zsh`).

## Managed Files

- `config.toml` — **co-owned with Codex**, rendered by `modify_private_config.toml`. Edit the fragments in `.chezmoitemplates/codex/` (at the chezmoi source root, `home/`), not this directory. See [config.toml](#configtoml).
- `AGENTS.md` — **GENERATED, do not edit directly.** Edit `agents-codex.md` for codex-specific instructions. Shared instructions come from `~/.config/agents/core.md`.
- `agents-codex.md` — Codex-specific global instructions (edit directly)
- `rules/*.md` — Execution policy rules (edit directly)

## config.toml

`modify_private_config.toml` is a chezmoi **modify template**. Codex and the
ChatGPT app write into `config.toml` constantly (project trust, hook trust
hashes, TUI counters, plugins, marketplaces, `notify`, `[mcp_servers.node_repl]`,
`/model`, `codex mcp add`), so the policy is **insist, don't own**:

- **Managed keys (ours)**: every fragment in `.chezmoitemplates/codex/*.toml`,
  rendered as a template (so `{{ .chezmoi.homeDir }}` works). Each leaf is set
  into the live file on apply, down to depth 3 (`mcp_servers.<name>.<key>`);
  deeper tables are set whole. A value changed in-app reverts on apply.
- **Everything else (Codex's)**: kept as-is from the live file.

Removing a key from a fragment stops enforcing it but leaves the live copy. To
delete it, add its dotted path to `$remove` at the top of the template.

Output is `toToml` of the merged data: comments live only in the fragments,
keys come out sorted and nested tables indented. Fragments must parse as TOML
together (each table once), or the render (and the apply) fails.

Preview with `chezmoi cat ~/.config/codex/config.toml`. Target is `private_`
(0600) because Codex writes it 0600.

## AGENTS.md

`run_onchange_after_generate-agents-md.sh.tmpl` concatenates
`~/.config/agents/core.md` + `agents-codex.md` on apply. Codex doesn't support
`@` imports, so we assemble at deploy time.

## Rex hook

`hooks.json` here is written by `rex skill setup` (driven by
`dot_config/rex/run_after_ensure-rex-agent-setup.sh`) and is not tracked. Its
required `[features] hooks = true` lives in
`.chezmoitemplates/codex/10-features.toml` — keep it there, or apply reverts it.

## NOT Tracked (runtime/sensitive)

- `auth.json` — credentials
- `history.jsonl` — command history
- `sessions/` — session transcripts
- `log/` — debug logs
- `~/.local/state/dotfiles/replaced/codex/` — copies the old concatenating generator saved before each rebuild (moved there by `run_once_before_migrate-replaced-copies.sh`). Nothing writes new ones; review and delete.
