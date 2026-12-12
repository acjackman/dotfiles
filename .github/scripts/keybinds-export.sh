#!/usr/bin/env bash
# Render the keybind configs for each CI profile (base, personal, moov) and
# write docs/keybinds.md from them. `--check` fails instead if the committed
# file is out of date. Used by `mise run keybinds` and the CI keybinds job.
#
# Renders into a temp dir with a throwaway chezmoi config and state file, so
# it never touches ~ or the real chezmoi state, and runs no hooks or scripts.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
TMP="$(mktemp -d "${TMPDIR:-/tmp}/keybinds.XXXXXX")"
trap 'rm -rf "$TMP"' EXIT

TARGETS=(
	.config/hammerspoon/init.lua
	.config/hammerspoon/Spoons
	.config/rex/init.lua
	.config/rex/rex-launch.lua
	"Library/Application Support/com.superlogical.rex/Shortcuts/shortcuts.json"
	.config/tuna/config.toml
	.config/aerospace/aerospace.toml
	.local/state/dotfiles/defaults/contexts.toml
	"Library/Application Support/Code/User/keybindings.json"
	"Library/Application Support/Cursor/User/keybindings.json"
	.t3/userdata/keybindings.json
	.config/ghostty/config
	.config/tmux/tmux.conf
	.config/tmux/tmux.reset.conf
	.config/zsh
	.config/nvim/init.lua
	.config/nvim/lua
	.config/lazygit/config.yml
	.config/yazi/keymap.toml
	.config/gh-dash/config.yml
)

contexts=()
for profile in base personal moov; do
	case "$profile" in
	base) extras='[]' ;;
	*) extras="[\"$profile\"]" ;;
	esac
	# Same mock data as the CI render job.
	cat >"$TMP/$profile.toml" <<TOML
[data]
hostname = "ci-runner"
email = "ci@example.com"
default_browser = "Google Chrome"
set_hostname = false
webdav_port = 56726
google_meet_app_id = ""
atuin_history_filter = []
atuin_cwd_filter = []
extras = $extras
TOML
	dest="$TMP/$profile"
	mkdir -p "$dest"
	cz=(--config "$TMP/$profile.toml" --persistent-state "$TMP/$profile.boltdb"
		--source "$ROOT/home" --destination "$dest" --no-tty)
	# Some targets are profile-only (Cursor is moov-only): render the managed ones.
	managed="$(chezmoi managed "${cz[@]}" --include=files,dirs,symlinks)"
	targets=()
	for t in "${TARGETS[@]}"; do
		grep -qxF "$t" <<<"$managed" || continue
		# chezmoi stats a target's parent before rendering it.
		mkdir -p "$(dirname "$dest/$t")"
		targets+=("$dest/$t")
	done
	chezmoi apply "${cz[@]}" --exclude=scripts,externals "${targets[@]}"
	contexts+=(--context "$profile=$dest")
done

python3 -I "$ROOT/home/dot_local/bin/executable_keybinds" export \
	--repo "$ROOT" "${contexts[@]}" --out "$ROOT/docs/keybinds.md" "$@"
