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
	.config/rex/init.lua
	"Library/Application Support/com.superlogical.rex/Shortcuts/shortcuts.json"
	.config/tuna/config.toml
	.config/aerospace/aerospace.toml
	.local/state/dotfiles/defaults/contexts.toml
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
	targets=()
	for t in "${TARGETS[@]}"; do
		# chezmoi stats a target's parent before rendering it.
		mkdir -p "$(dirname "$dest/$t")"
		targets+=("$dest/$t")
	done
	chezmoi apply \
		--config "$TMP/$profile.toml" \
		--persistent-state "$TMP/$profile.boltdb" \
		--source "$ROOT/home" \
		--destination "$dest" \
		--exclude=scripts,externals \
		--no-tty \
		"${targets[@]}"
	contexts+=(--context "$profile=$dest")
done

python3 -I "$ROOT/home/dot_local/bin/executable_keybinds" export \
	--repo "$ROOT" "${contexts[@]}" --out "$ROOT/docs/keybinds.md" "$@"
