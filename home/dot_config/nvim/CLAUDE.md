# Neovim Config

After making changes to files in this directory, run `chezmoi apply` to deploy changes.

The `run_onchange_restore_nvim.sh.tmpl` script runs automatically when `data/nvim/lazy-lock.json` changes, restoring Neovim plugins via `nvim --headless "+Lazy! restore"`.

## Worktree Apply

**Do not use `chezmoi apply` to trigger plugin restore from a worktree** — the `run_onchange_` checksum tracks `data/nvim/lazy-lock.json` and will pollute persistent state.

Instead, restore plugins directly:

```sh
nvim --headless "+Lazy! restore" +qa
```

## Tool resolution (mise and Mason)

`lua/exact_plugins/mason.lua` sets Mason's `PATH = "append"` (default: `prepend`), so LSPs, linters and formatters already on PATH from mise, Homebrew or Go win, and Mason fills the gaps. This lets a repo's mise pin (e.g. `golangci-lint`) apply inside nvim, and keeps tools current through `mise upgrade`, since LazyVim never upgrades installed Mason packages.

**Any tool nvim uses that is pinned in some repo's mise config also needs a global version in `data/mise/config.toml`.** mise shims are global: without one, the shim is still on PATH everywhere, passes nvim's `executable()` check, beats Mason's working copy, and errors outside that repo. `mise which <tool>` from `/` shows whether a global version resolves.

`tree-sitter` is the one that fails indirectly: nvim-treesitter builds parsers with the CLI, so when it's broken or too old, plugin updates bring new queries but parsers stay old, and nvim reports `Query error ... Invalid node type` / `Impossible pattern` (often through noice). Fix the CLI, then run `:TSUpdate` and restart nvim.
