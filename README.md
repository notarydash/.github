# notarydash/.github

Shared GitHub Actions and the default PR template for NotaryDash repos.

`pr-checklist` checks that every PR description has complete pre-merge and post-merge checklists. See
[the rules](rules/pr-checklist.md). After editing a description, re-run the failed check:

```bash
gh run rerun <run-id> --failed
```

Run the tests:

```bash
python3 -m unittest discover -s tests -v
```
