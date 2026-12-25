import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from sync_rules import sync  # noqa: E402

TARGET = "# Top\n\n<!-- PR-CHECKLIST:START -->\nold\n<!-- PR-CHECKLIST:END -->\n\n## After\n"


class Sync(unittest.TestCase):
    def test_replaces_only_the_block_and_is_repeatable(self):
        once = sync("## Rules\n\n- new \\1\n", TARGET)
        self.assertTrue(once.startswith("# Top\n\n<!-- PR-CHECKLIST:START "))
        self.assertTrue(once.endswith("-->\n## Rules\n\n- new \\1\n<!-- PR-CHECKLIST:END -->\n\n## After\n"))
        self.assertEqual(sync("## Rules\n\n- new \\1\n", once), once)

    def test_bad_markers_fail(self):
        for target in ("no markers\n", TARGET + TARGET, "<!-- PR-CHECKLIST:END -->\n<!-- PR-CHECKLIST:START -->\n"):
            with self.assertRaises(ValueError):
                sync("x", target)

    def test_markers_in_the_source_fail(self):
        with self.assertRaises(ValueError):
            sync("<!-- PR-CHECKLIST:END -->", TARGET)


if __name__ == "__main__":
    unittest.main()
