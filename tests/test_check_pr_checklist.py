import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_pr_checklist import check, is_live  # noqa: E402

OK_NONE = "## Summary\n\nDocs only.\n\n## Pre-merge checklist\n\nNone.\n\n## Post-merge checklist\n\nNone.\n"


class IsLive(unittest.TestCase):
    def test_mutating(self):
        for cmd in [
            "gcloud run services update notarydash-reverb --timeout=3600 --region=us-west1",
            "gcloud run deploy app --image=x",
            "gcloud beta run jobs execute migrate",
            "gcloud builds triggers run app-main --branch=main",
            "gcloud compute firewall-rules delete nd-dev-allow-8055",
            "$ gcloud secrets versions add X --data-file=-",
            "scp a.yml nd-dev-cf:/docker/a.yml",
            "ssh nd-dev-cf 'cd /docker/x && docker compose up -d'",
            "ssh -o BatchMode=yes nd-dev-cf 'sudo systemctl restart nd-queue-sync'",
            "kubectl apply -f x.yaml",
            "docker compose up -d",
            "php artisan migrate --force",
            "UPDATE users SET a=1",
            "gh api -X DELETE repos/o/r",
            "cd /x && rm -rf build",
        ]:
            self.assertTrue(is_live(cmd), cmd)

    def test_read_only(self):
        for cmd in [
            "gcloud run services describe notarydash-reverb --region=us-west1",
            "gcloud run revisions list --service=x",
            "gcloud builds triggers list",
            "ssh -o ConnectTimeout=10 -o BatchMode=yes nd-app-cf",
            "ssh nd-dev-cf 'docker ps --format {{.Names}}'",
            "python3 -m pytest -q",
            "bin/90-inventory.sh notarydash",
            "SELECT 1",
            "git log --oneline",
            "crontab -l",
        ]:
            self.assertFalse(is_live(cmd), cmd)


class Check(unittest.TestCase):
    def test_none_none_passes(self):
        self.assertEqual(check(OK_NONE), [])

    def test_missing_sections(self):
        errors = check("## Summary\n\nx\n")
        self.assertIn("missing the Pre-merge checklist section", errors[0])
        self.assertIn("missing the Post-merge checklist section", errors[1])

    def test_inline_command_outside_checklist_fails(self):
        # The PR #22 miss: a live fix in a drift bullet while Post-merge said "None".
        body = OK_NONE.replace("Docs only.", "- Reverb: live fix, not run: `gcloud run services update "
                               "notarydash-reverb --timeout=3600 --region=us-west1 --project=notarydash`.")
        errors = check(body)
        self.assertEqual(len(errors), 1)
        self.assertIn("command outside the checklists", errors[0])

    def test_fenced_command_outside_checklist_fails(self):
        body = OK_NONE.replace("Docs only.", "```bash\ndocker compose up -d\n```")
        self.assertIn("command outside the checklists", check(body)[0])

    def test_loud_checklist_passes(self):
        body = OK_NONE.replace("## Post-merge checklist\n\nNone.\n", (
            "## ⚠️ **POST-MERGE: RUN THESE COMMANDS**\n\n```bash\n"
            "gcloud run services update notarydash-reverb --timeout=3600 --region=us-west1 --project=notarydash\n"
            "```\n"))
        self.assertEqual(check(body), [])

    def test_quiet_header_with_commands_fails(self):
        body = OK_NONE.replace("None.\n", "```bash\ndocker compose up -d\n```\n", 2)
        self.assertTrue(any("large bold header" in e for e in check(body)))

    def test_vague_checklist_fails(self):
        # The PR #23 miss: "e.g." instead of the command.
        body = OK_NONE.replace("## Post-merge checklist\n\nNone.\n", (
            "## ⚠️ **POST-MERGE: RUN THESE COMMANDS**\n\nCheck the queue keys, e.g. `LLEN queues:default`.\n"))
        self.assertTrue(any("'e.g.'" in e for e in check(body)))

    def test_placeholder_needs_source_comment(self):
        loud = "## ⚠️ **POST-MERGE: RUN THESE COMMANDS**\n\n```bash\n{}\n```\n"
        bad = OK_NONE.replace("## Post-merge checklist\n\nNone.\n", loud.format("ssh <host> 'docker compose up -d'"))
        good = OK_NONE.replace("## Post-merge checklist\n\nNone.\n",
                               loud.format("ssh <host> 'docker compose up -d'  # host: nd-dev-cf"))
        self.assertTrue(any("placeholder <host>" in e for e in check(bad)))
        self.assertEqual(check(good), [])

    def test_split_command_blocks_fail(self):
        # One block per step made the reviewer copy eight snippets in order.
        for kind in ("Pre", "Post"):
            body = OK_NONE.replace(f"## {kind}-merge checklist\n\nNone.\n", (
                f"## ⚠️ **{kind.upper()}-MERGE: RUN THESE COMMANDS**\n\n**1. Stop.**\n\n```bash\ndocker stop a\n```\n\n"
                "**2. Check.**\n\n```bash\ncurl -sS https://x.test\n```\n"))
            errors = check(body)
            self.assertEqual(len(errors), 1, errors)
            self.assertIn(f"{kind}-merge checklist has extra command blocks", errors[0])

    def test_separate_block_needs_a_reason_each_time(self):
        body = OK_NONE.replace("## Post-merge checklist\n\nNone.\n", (
            "## ⚠️ **POST-MERGE: RUN THESE COMMANDS**\n\n```bash\ndocker compose pull &&\n  docker compose up -d\n```\n\n"
            "**Separate:** drops data, so confirm the backup first.\n\n```bash\ndocker volume rm old\n```\n"))
        self.assertEqual(check(body), [])
        self.assertEqual(len(check(body + "\n```bash\ndocker stop a\n```\n")), 1)
        self.assertEqual(len(check(body.replace("drops data, so confirm the backup first.", ""))), 1)

    def test_row_of_one_command_blocks_fails_anywhere(self):
        def rows(between, count=3, block="```bash\ncurl -sS https://x.test\n```\n"):
            body = OK_NONE.replace("Docs only.", f"\n{between}\n".join([block] * count))
            return [e for e in check(body) if "blocks in a row" in e]

        for between in ("", "Then check the second host.", "### Step", "**2. Next.** Verify: prints 200."):
            self.assertEqual(len(rows(between)), 1, between)
        self.assertEqual(len(rows("", block="```\ncurl -sS \\\n  https://x.test\n```\n")), 1)
        self.assertEqual(rows("", count=2), [])
        self.assertEqual(rows("Separate: check the output first."), [])
        self.assertEqual(rows("## Next section"), [])
        self.assertEqual(rows("word " * 61), [])
        self.assertEqual(rows("", block="```json\n{}\n```\n"), [])
        self.assertEqual(rows("", block="```bash\na &&\n  b\n```\n"), [])

    def test_one_block_per_checklist_passes(self):
        block = ("## ⚠️ **{}-MERGE: RUN THESE COMMANDS**\n\n```bash\nset -euo pipefail\n\n"
                 "# 1. Stop. Roll back: docker start a\ndocker stop a\n\n# 2. Verify: prints 200\n"
                 "curl -sS https://x.test\n```\n\nTo undo step 1, run `docker start a`.\n")
        self.assertEqual(check(block.format("PRE") + "\n" + block.format("POST")), [])

    def test_inline_only_commands_in_checklist_fail(self):
        body = OK_NONE.replace("## Post-merge checklist\n\nNone.\n", (
            "## ⚠️ **POST-MERGE: RUN THESE COMMANDS**\n\n1. `docker stop a`\n2. `docker compose up -d`\n"))
        errors = check(body)
        self.assertEqual(len(errors), 2, errors)
        self.assertIn("in a fenced block", errors[0])

    def test_read_only_commands_outside_checklists_allowed(self):
        body = OK_NONE.replace("Docs only.", "Verified with `gcloud run services describe x` and `pytest -q`.")
        self.assertEqual(check(body), [])


if __name__ == "__main__":
    unittest.main()
