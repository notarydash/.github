#!/usr/bin/env python3
"""Copy a rules file into the marked block of another file.

Usage: sync_rules.py SOURCE TARGET

TARGET must already hold one PR-CHECKLIST:START and one PR-CHECKLIST:END marker line. The start marker records the
sha256 of the block, so the target repo's tests can tell when somebody edited the copy by hand.
"""
import hashlib
import re
import sys
from pathlib import Path

START = re.compile(r"^<!-- PR-CHECKLIST:START\b.*-->$", re.M)
END = re.compile(r"^<!-- PR-CHECKLIST:END -->$", re.M)


def sync(source, target):
    starts, ends = list(START.finditer(target)), list(END.finditer(target))
    if len(starts) != 1 or len(ends) != 1 or starts[0].end() > ends[0].start():
        raise ValueError("expected one PR-CHECKLIST:START marker followed by one PR-CHECKLIST:END marker")
    block = source.strip() + "\n"
    if START.search(block) or END.search(block):
        raise ValueError("the rules file must not contain PR-CHECKLIST markers")
    digest = hashlib.sha256(block.encode()).hexdigest()
    start = (f"<!-- PR-CHECKLIST:START Generated: edit rules/pr-checklist.md in notarydash/.github instead. "
             f"sha256={digest} -->\n")
    return target[:starts[0].start()] + start + block + target[ends[0].start():]


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    source, target = map(Path, sys.argv[1:])
    before = target.read_text(encoding="utf-8")
    try:
        after = sync(source.read_text(encoding="utf-8"), before)
    except ValueError as error:
        raise SystemExit(f"{target}: {error}") from None
    if after == before:
        print(f"{target}: already up to date")
        return
    target.write_text(after, encoding="utf-8")
    print(f"{target}: updated from {source}")


if __name__ == "__main__":
    main()
