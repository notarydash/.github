## Pull Requests — Merge Checklists

- Every PR body ends with a **Pre-merge checklist** and a **Post-merge checklist**. Write "None" under a checklist with no steps; never omit it.
- When any command must run before or after merge (migrations, secret or config writes, cache clears, queue restarts, deploy triggers, backfills, infra applies), put it under a large bold header so a reviewer cannot miss it:
  - `## ⚠️ **PRE-MERGE: RUN THESE COMMANDS**`
  - `## ⚠️ **POST-MERGE: RUN THESE COMMANDS**`
- List the COMPLETE command set in order, copy-pasteable: every command, with its project, environment, region, and flags spelled out. No "etc.", "as usual", "see README", or placeholders the reader must work out. Mark any value that must be supplied, such as a secret, and say where to get it.
- Write commands to be pasted into a terminal. Chain them with `&&` whenever possible, so one paste runs the sequence and a failure stops it. Put them in one fenced code block per checklist, or in one complete shell script that the block runs, not a block per step.
- Do not group commands for the sake of having them all in one place. Consider which may fail and which are dangerous to group: destructive or hard-to-reverse steps, steps that need a person to check a result first, and steps that wait on a deploy. Give each of those its own block, with a line before it that says `Separate: <reason>`. **The `pr-checklist` check rejects a PR with an extra block that lacks that line.**
- Keep `#` comments out of pasted blocks: interactive zsh runs them as commands, and an apostrophe in one opens a quote. Comments inside a script file are fine. Put `&&` at the end of a line, and do not paste `set -e` or `exit`, which can close the reader's terminal.
- In text next to the block, state what each command changes, how to verify it worked, and how to roll it back. Say who runs it and when, such as before approval, immediately after merge, or after the deploy finishes.
- Update both checklists whenever later commits change the required steps.
- Every change reaches `main` through a PR, so CI checks run on `pull_request`. Do not add `push: main` triggers to GitHub Actions workflows; after merge, only release, deploy, or sync workflows run on `main`.
- Any command the PR leaves for a human to run goes in a checklist: anything that changes live state (`gcloud`, `ssh`, `scp`, `kubectl`, `docker compose`, `artisan`, `terraform`, SQL), whether the merge requires it or the work surfaced it. Elsewhere in the PR, refer to the checklist step; never put the command itself there. "None" is valid only when the body has no such command outside the checklists.
- Before opening or editing a PR, search its body for those commands and move every hit into a checklist. The org `pr-checklist` check enforces this and fails the PR otherwise; after fixing the body, re-run it with `gh run rerun <run-id> --failed`.
