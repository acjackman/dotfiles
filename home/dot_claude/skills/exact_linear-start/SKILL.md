---
description: Start work on a Linear issue with the Linear start prompt, in this thread when it's fresh and in the issue's repo, else in a new T3 worktree thread (stands in for Linear's removed "Work on issue" button).
disable-model-invocation: true
argument-hint: <ISSUE-ID or URL> [--repo <path>] [extra instructions]
---

# Linear start

Start one Linear issue with the start prompt, in exactly one working thread, using the T3 MCP tools. **Reuse** this thread when it is fresh and already in the issue's project; otherwise **redirect** to a new worktree thread and settle this one. (`,linear-start` is the terminal and Linear-button version of this; this skill shares its prompt and repo maps, not its code.)

## Arguments

`$ARGUMENTS`: an issue ID (`INFRA-123`) or Linear issue URL, optionally `--repo <path>`, then optional extra instructions for the work.

## Terms

- **Fresh**: this thread was opened for this launch. `/linear-start` (or `$linear-start`) is the first user message of this conversation, and `t3_thread_read` on `currentThreadId` shows `runCount` 1, `pinned` false and `pullRequestCount` 0. A long-lived thread (XO, a working thread) is never fresh, even after a context reset.
- **`currentThreadId`**: this thread's id, returned in every `t3_thread_search` result; run one search before the fresh check.
- **`<default>`**: a repo's default branch: `git -C <that repo> symbolic-ref --short refs/remotes/origin/HEAD` minus `origin/`, else `main`. Always of the repo the command runs in.
- **Git writes and remote queries** (fetch, ls-remote, branch, switch, merge, worktree add) touch the repo's shared git dir, outside this worktree, which the Bash sandbox blocks (`could not write config file … Operation not permitted`; a half-applied rename leaves the branch config behind). Run them with `dangerouslyDisableSandbox: true` from the first try: a deliberate exception to sandbox-first.
- **Clean check** of a worktree: after `git fetch origin <default>`, `git status --porcelain` and `git rev-list origin/<default>..HEAD` are both empty.

## Steps

1. **Fetch the issue** with the Linear MCP `get_issue` (`includeRelations: true`). Done when you hold its identifier, title, full description, `gitBranchName`, team, project (if any) and relations.
2. **Render the message**:
   - [`prompt.md`](prompt.md) with `{{issue}}` replaced by the identifier. Any extra instructions go after it as their own paragraph.
   - A blank line, then the issue as Linear's context block renders it, description verbatim:

     ```xml
     <issue identifier="INFRA-123">
     <title>…</title>
     <description>
     …
     </description>
     <team name="Infra"/>
     <project name="…"/>            <!-- only when set -->
     <issue-relations>               <!-- only the kinds it has -->
     <blocks>…</blocks> <blocked-by>…</blocked-by> <related>…</related> <duplicate-of>…</duplicate-of>
     <!-- each holds <issue-ref identifier="INFRA-1" title="…"/> lines -->
     </issue-relations>
     </issue>
     ```
3. **Find the repo**, first hit wins:
   1. `--repo` in the arguments;
   2. `[projects]` (keyed by Linear project name) in `~/.local/state/linear-start/repos.toml` (remembered picks), then `~/.config/linear-start/repos.toml`;
   3. `[teams]` (keyed by team key, `INFRA`) in the same two files. When this fresh thread sits in a different repo, or the issue names another repo as where the change goes, `AskUserQuestion` between them instead of picking;
   4. this thread's repo, when it is fresh;
   5. `AskUserQuestion`, offering the repos of `t3_project_list` and the checkouts under `~/dev/*/*`. Remember the answer (outside the sandbox): `mkdir -p ~/.local/state/linear-start && touch ~/.local/state/linear-start/repos.toml && K=<TEAM> V=<repo> yq -i -p toml -o toml '.teams[strenv(K)] = strenv(V)' ~/.local/state/linear-start/repos.toml`.

   A repo is the parent of `git -C <path> rev-parse --path-format=absolute --git-common-dir`.
4. **Find its T3 project**: the `t3_project_list` entry whose workspace root is the repo or a checkout inside it (page through all). With none, `t3_project_create` with `title` the repo's basename, `workspaceRoot` a checkout (the repo root when `git -C <repo> rev-parse --is-inside-work-tree` is true, else its `<default>` worktree from `git worktree list`), and `scripts`: `[{"id":"wt-hooks","name":"Worktrunk hooks","command":"t3-worktree-hooks","icon":"configure","runOnWorktreeCreate":true,"async":false}]`.
5. **Find an existing thread**, never counting `currentThreadId`:
   - `t3_thread_search` with that project's `projectId`, for the `gitBranchName`, then the issue ID. A hit counts when `t3_thread_read` shows `branch` = `gitBranchName` or `list_thread_issues` shows the issue.
   - Then git, for **earlier work** no active thread holds: a worktree with `gitBranchName` checked out (`git -C <repo> worktree list`), a local `gitBranchName` branch, or a remote one (`git -C <repo> ls-remote --exit-code --heads origin '<gitBranchName>'`: exit 0 exists, 2 absent, anything else is an error to report). A worktree that `t3_worktree_list` ties to a thread makes that thread the existing one. Otherwise `AskUserQuestion`: continue on it, or stop. Continuing is a redirect with this `workspaceStrategy`:
     - worktree: `{type: "existing_worktree", worktreePath}`;
     - local branch only: `p=~/.t3/worktrees/<repo basename>/<gitBranchName, / → ->`, `git -C <repo> worktree add "$p" '<gitBranchName>' && t3-worktree-hooks "$p"`, then `{type: "existing_worktree", worktreePath: "$p"}`;
     - remote only: `{type: "worktree", baseRef: "origin/<gitBranchName>", branch: "<gitBranchName>", startFromOrigin: true}`.
6. **Choose**. Reuse only when all hold:
   - this thread is fresh;
   - no existing thread or earlier work;
   - this thread's `projectId` (from `t3_thread_read`) is the step-4 project;
   - if `t3_worktree_status` shows a worktree, it is on a `t3/…` branch and passes the clean check.

   Anything else is a redirect.

### Reuse

7. **Put the thread on the issue branch**, one git step in the worktree:
   - **Worktree attached:** `git merge --ff-only --no-overwrite-ignore origin/<default> && git branch -m '<gitBranchName>'`, using step 6's fetch. The rename carries T3's `t3-merge-base` keys to the new name. On any failure, stop and report the state. Never `-M`.
   - **No worktree:** step 9 hands the thread into one.
8. **Label** it: `link_issue` with key `<ID>` (no threadId), and `t3_thread_update` `rename` to the issue title, shortened, without the ID.
9. **Start the work**:
   - **Worktree attached:** follow the rendered message as the user's request, in this thread, now.
   - **No worktree:** `t3_worktree_handoff` with `branch` `<gitBranchName>`, `baseRef` `origin/<default>`, `startFromOrigin: true`, and the rendered message as `continuationPrompt`. It is the last call of the turn; the thread resumes in the worktree with the message.

### Redirect

7. **Open the work thread**:
   - **Existing thread:** that's the one; `t3_thread_organize` `unsettle` it if settled, and `link_issue` it if not linked. Extra instructions are not sent to it; say so.
   - **Otherwise:** `t3_thread_launch` with:
     - the project's `projectId`, the rendered message, `generateTitle: true`, and a placeholder `title`: the issue title, without the ID;
     - `workspaceStrategy`: step 5's when it found earlier work, else `{type: "worktree", baseRef: "origin/<default>", branch: "<gitBranchName>", startFromOrigin: true}`;
     - `modelSelection`: the project's `defaultModelSelection` when set (an `options` list of `{id, value}` becomes an object keyed by id); else, for a repo under `~/dev/moov/`, `{instanceId: "moov-team", model: "claude-opus-5-5"}` unless this thread already runs on a `moov-*` instance; else omit (inherit);
     - a `clientRequestId` of `linear-start-<ID>-<currentThreadId>`, reused on retry.

     Then `t3_thread_read` the returned `threadId` and check its `branch` is `gitBranchName` and it has a `worktreePath`; report and stop if not. Then `link_issue` with it and key `<ID>`.
8. **Report** the thread's `link`.
9. **Settle this thread** when it is fresh and step 7 confirmed the thread and linked the issue:
   - If it has a worktree on a `t3/…` branch that passes the clean check (against its own repo's `<default>`), free it: `git switch --detach --no-overwrite-ignore origin/<default> && git branch -d '<that t3/… branch>'`. The directory stays for the turn's end; `,g-cleanup-wt` reaps a clean detached worktree on the default branch.
   - `t3_thread_organize` with action `settle` and no `threadId`.
