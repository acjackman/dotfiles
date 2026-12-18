# CLI Tools

Prefer modern tools for interactive and exploratory work. Standard tools are fine in scripts and CI.

## Search & Navigation

| Task | Tool | Notes |
|------|------|-------|
| Content search | `rg` | Prefer over `grep` |
| File finding | `fd` | Prefer over `find` |
| File listing | `eza --group-directories-first` | Prefer over `ls` |
| Directory trees | `tre --limit 3` | Prefer over `tree` |

## Development

| Tool | Purpose |
|------|---------|
| `mise` | Runtime and task management (see `mise.md`) |
| `gh` | GitHub CLI — use for all GitHub operations |
| `lazygit` | Git TUI — available for interactive git work |
| `worktrunk` (`wt`) | Git worktree management (see `git.md`) |

### Editing PR descriptions

In T3, read and edit PR bodies with `pull_request_read` / `pull_request_update` (pass `repository`), not `gh pr view --json body` + `gh pr edit`. In the Bash sandbox `gh pr view` once returned another repo's PR body, and writing it back clobbered the right PR's description (2026-12-16). Whatever tool you use, check what you read before writing it back.
