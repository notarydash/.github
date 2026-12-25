# notarydash/.github

Org-wide GitHub Actions for NotaryDash.

## pr-checklist

`.github/workflows/pr-checklist.yml` fails a PR whose description breaks the merge-checklist rules (the
"Pull Requests — Merge Checklists" section of `notarydash-plugins/notarydash/templates/AGENTS.md`):

- both a Pre-merge and a Post-merge checklist section, `None` when empty
- no live-state command (`gcloud … update`, `scp`, `ssh host 'docker compose up'`, `kubectl apply`,
  `artisan migrate`, SQL writes, …) in code anywhere outside those sections
- commands in a checklist sit under `## ⚠️ **PRE-MERGE: RUN THESE COMMANDS**` / `**POST-MERGE: …**`
- no "e.g.", "etc.", "as usual", "see README" in a checklist; each `<placeholder>` in a command has a
  `# comment` saying where its value comes from
- a checklist's commands chained in one fenced block, or one block that runs a complete shell script; commands that
  are unsafe to group get their own block after a `Separate: <reason>` line. An unexplained extra block, or
  live-state commands given only in inline code, fails the PR
- no row of three or more one-command shell blocks anywhere in the description, even with a short paragraph between
  them; chain them with `&&`. A `Separate: <reason>` line ends a row

It runs in every repo as an organization ruleset workflow ("Require workflows to pass before merging").
Ruleset workflows fire only on opened/synchronize/reopened, so the check reads the description from the API
when it runs: after editing a description, re-run the failed check with `gh run rerun <run-id> --failed`.

The repo is public so the workflow can run in both public and private repos (GitHub requires the workflow's
repo to be at least as visible as the repos it runs in). It holds no secrets.

Run it locally against any PR:

```bash
gh pr view 22 -R notarydash/notarydash-cloud-infra --json body -q .body | python3 scripts/check_pr_checklist.py -
python3 -m unittest discover -s tests -v
```
