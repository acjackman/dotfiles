# -*- mode: sh -*-
alias enw="emacs -nw"
alias e="$VISUAL"
alias ,e=" nvim -c 'lua require(\"lazyvim.util\").pick(\"files\")()'"

alias ls='eza --group-directories-first'
alias ll='eza --group-directories-first -lah'
alias tree='tre --limit 3'

alias ,clear='clear && if [ -v TMUX ]; then; tmux clear-history; fi'

alias trim='tr -d "\n"'

alias oc="opencode"

# Command Shortcuts
alias dcmp="docker compose"
alias o=open

alias rgf="rg --files-with-matches"

alias wm="workmux"

# Worktrunk
alias wts="wt switch"
wtc() {
  # Create worktree and open in a new tmux window
  wt switch --no-cd --create "$@" || return $?

  # Extract branch name (first non-flag argument)
  local branch
  for arg in "$@"; do
    case "$arg" in
      --*=*) continue ;;
      --*) shift; continue ;;  # skip --flag value pairs
      *) branch="$arg"; break ;;
    esac
  done

  local wt_path
  wt_path=$(wt list --format=json | jq -r --arg b "$branch" '(.items // .)[] | select(.branch == $b) | (.worktree.path // .path)')
  [[ -z "$wt_path" ]] && { echo "Could not find worktree for branch: $branch" >&2; return 1; }

  local name
  name=$(tmux-window-name "$wt_path")
  tmux select-window -t ":=$name" 2>/dev/null || \
    tmux new-window -n "$name" -c "$wt_path"
  echo "◎ Opened tmux window \e[1m$name\e[0m @ $wt_path"
}
alias wtd="wt switch '^'"
wtr() { wt switch "$@" && cd "$(git rev-parse --show-toplevel)"; }
alias wtrm="wt remove"
alias wtm="wt merge"
alias wt-stack="wt switch --create --base=@"
alias wtmd="wt merge '^'"
alias wtprd="WTPR_INCLUDE_DRAFTS=true wtpr"

# Tools
alias lspath='tr ":" "\n" <<< "$PATH"'
alias lspathu='tr ":" "\n" <<< "$PATH" | awk "!seen[\$0]++"'

alias sshfingerprint="ssh-keygen -l -E md5 -f"
alias count_unique='cut -f 1 | sort | uniq -c'
alias json2yaml="yq eval -P"
alias yaml2json="yq eval --tojson"

alias ,show-aliases="export ZSH_PLUGINS_ALIAS_TIPS_REVEAL=1"

# mise
alias ,r="mise run"

# git
alias g=git
lg() {
  if [[ "$(git rev-parse --is-bare-repository 2>/dev/null)" == "true" ]]; then
    local default_branch
    default_branch=$(wt config state default-branch 2>/dev/null)
    lazygit --git-dir=.bare --work-tree="${default_branch:-.}" "$@"
  else
    lazygit "$@"
  fi
}
alias gitsweep="git branch --merged | egrep -v '(^\*|master|dev.*|stg|prod|develop|release/.*)' | xargs git branch -d && git remote | xargs git remote prune && echo 'Branches Remaining: ' && git --no-pager branch | head -n 20"
alias git-hew-wip="git branch | sed '/^\*/d' | sed '/^\+/d' | xargs git branch -D"

alias ,gwa="git worktree add"
alias ,gwrm='cd $(g home) && g w remove $(pwd) && cd $(dirname $(pwd))'

# github
alias ,opr="gh pr view --web"
alias ,lo="open-linear"
alias ,gho='gh repo view --web'
alias ,ghpro="gh pr view --web"
alias ,ghprn="gh pr view --json number --jq number"

# claude
alias claude-tmp="claude -p --no-session-persistence"
alias claude-up="brew update && brew upgrade claude-code"

# fancier ping
alias ping='prettyping --nolegend'

# IP addresses
alias ip="dig +short myip.opendns.com @resolver1.opendns.com"
alias localip="ipconfig getifaddr en1"
alias ips="ifconfig -a | perl -nle'/(\d+\.\d+\.\d+\.\d+)/ && print $1'"
alias whois="whois -h whois-servers.net"

# Flush Directory Service cache
alias flushdns="sudo killall -HUP mDNSResponder"

# View HTTP traffic
alias sniff="sudo ngrep -d 'en0' -t '^(GET|POST) ' 'tcp and port 80'"
alias httpdump="sudo tcpdump -i en0 -n -s 0 -w - | grep -a -o -E \"Host\: .*|GET \/.*\""

# Python
alias pip='python -m pip'

# Cloud
alias awswhoami="aws-cli sts get-caller-identity"

# Terraform
alias tf='terraform'
alias tfi='terraform init'
alias tfp='terraform plan'
alias tfa='terraform apply'
alias tfat='terraform apply -target'
alias tfaaa='terraform apply --auto-approve'
alias tffmt='terraform fmt -check -recursive'

# Spacelift
alias splogin='unset SPACELIFT_API_TOKEN; spacectl whoami > /dev/null || spacectl profile login; export SPACELIFT_API_TOKEN=$(spacectl profile export-token)'

# Config
alias chezmoi-local="chezmoi -S ~/.local/share/chezmoi-local --config ~/.config/chezmoi-local/chezmoi.toml"
alias ,c='chezmoi'
alias ,cl='chezmoi-local'
function ,cle() (
  pushd ~/.local/share/chezmoi-local > /dev/null
  chezmoi-local edit $@
)


# Common projects
alias dotfiles="tat dotfiles"
alias notes="tat notes"

# Jump points
alias ,jc="pushd ~/.local/share/chezmoi > /dev/null"
alias ,jcl="pushd ~/.local/share/chezmoi-local > /dev/null"
alias ,jn="pushd ~/notes > /dev/null"

# Browse a folder in Tuna: `,tb` for the current directory, `,tb <path>` for another
function ,tb() { tuna browse "${${1:-.}:a}" }
