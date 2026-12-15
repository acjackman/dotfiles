---
description: Start work on a Linear issue with the Linear start prompt, in this thread when it's fresh and in the issue's repo, else in a new T3 worktree thread (stands in for Linear's removed "Work on issue" button).
disable-model-invocation: true
argument-hint: <ISSUE-ID> [repo path] [extra instructions]
---

# Linear start

Start one Linear issue with the start prompt, in exactly one working thread, using the T3 MCP tools. **Reuse** this thread when it is fresh and already in the issue's project; otherwise **redirect** to a new worktree thread and settle this one. (`,linear-start` is the terminal and Linear-button version of this; this skill shares its prompt and repo maps, not its code.)

## Arguments

`$ARGUMENTS`: an issue ID (`INFRA-123`) or Linear issue URL, optionally a repo path, optionally extra instructions for the work.

## Steps

1. **Fetch the issue** with the Linear MCP `get_issue` (`includeRelations: true`). Done when you hold its identifier, title, full description, `gitBranchName`, team, project (if any) and relations.
2. **Render the message**:
   - [`prompt.md`](prompt.md) with `{{issue}}` replaced by the identifier. Any extra instructions from the arguments go after it as their own paragraph.
   - A blank line, then the issue as Linear's context block renders it, description verbatim:

     ```xml
     <issue identifier="INFRA-123">
     <title>…</title>
     <description>
     …
     </description>
     <team name="Infra"/>
     <project name="…"/>            <!-- only when set -->
     <issue-relations>               <!-- only when it has relations -->
     <related>
     <issue-ref identifier="INFRA-1" title="…"/>
     </related>
     </issue-relations>
     </issue>
     ```
3. **Find the repo**, first hit wins:
   1. a repo path in the arguments;
   2. the maps `~/.local/state/linear-start/repos.toml` (remembered picks), then `~/.config/linear-start/repos.toml`: `[projects]` keyed by Linear project name beats `[teams]` keyed by team key (`INFRA`);
   3. this thread's repo, when this thread is fresh (`/linear-start` is the first message of this conversation);
   4. ask the user, offering the repos of `t3_project_list`. Record the answer as `teams.<KEY>` in the remembered map (`K=… V=… yq -i -p toml -o toml '.teams[strenv(K)] = strenv(V)'`).

   A repo is the parent of `git -C <path> rev-parse --path-format=absolute --git-common-dir`.
4. **Find its T3 project**: the `t3_project_list` entry whose workspace root is the repo or a checkout inside it. With none, `t3_project_create` it at a checkout (the repo root, or for a bare-layout repo its default-branch worktree) with `scripts`: `[{"id":"wt-hooks","name":"Worktrunk hooks","command":"t3-worktree-hooks","icon":"configure","runOnWorktreeCreate":true,"async":false}]`.
5. **Find an existing thread**: `t3_thread_search` for the `gitBranchName`, then the issue ID; a hit counts when `list_thread_issues` shows the issue or its branch is `gitBranchName`.
6. **Choose**. Reuse only when all hold:
   - this thread is fresh;
   - no existing thread;
   - this thread is in that project;
   - its worktree (`t3_worktree_status`), if any, is clean with no commits beyond `origin/<default>`.

   Anything else is a redirect.

### Reuse

7. **Put the thread on the issue branch**, from a fresh `origin/<default>`:
   - **Worktree attached:** in the worktree, `git fetch origin <default>`, `git branch -m <gitBranchName>` (a rename carries T3's `t3-merge-base` keys in the branch config to the new name), then `git reset --hard origin/<default>` (safe: step 6 checked it is clean with no commits of its own). The rename writes the repo's shared git config, which the moov Bash sandbox denies (`could not write config file … Operation not permitted`); run it outside the sandbox.
   - **No worktree:** step 9 hands the thread into one.
8. **Label** it: `link_issue` with key `<ID>` (no threadId), and `t3_thread_update` with `regenerate_title`.
9. **Start the work**:
   - **Worktree attached:** follow the rendered message as the user's request, in this thread, now.
   - **No worktree:** `t3_worktree_handoff` with `branch` `<gitBranchName>`, `baseRef` `origin/<default>`, `startFromOrigin: true`, and the rendered message as `continuationPrompt`. It is the last call of the turn; the thread resumes in the worktree with the message.

### Redirect

7. **Open the work thread**:
   - **Existing thread:** that's the one; give its link.
   - **Otherwise:** `t3_thread_launch` with the project's `projectId`, the rendered message, `generateTitle: true`, a placeholder `title` (the branch slug without any `user/` prefix or issue ID, dashes as spaces; the linked issue shows the key), and `workspaceStrategy` `{type: "worktree", baseRef: "origin/<default>", branch: "<gitBranchName>", startFromOrigin: true}`. Then `link_issue` with its `threadId` and key `<ID>`.
8. **Report** the thread's `link`.
9. **Settle this thread** when it is fresh: `t3_thread_organize` with action `settle` and no `threadId`. A thread that held other work before (XO, a working thread) stays as it is.
