#!/usr/bin/env python3
"""Fail a PR whose body breaks the NotaryDash merge-checklist rules.

Usage: check_pr_checklist.py BODY_FILE   (reads stdin when BODY_FILE is "-")

Rules (see notarydash-plugins templates/AGENTS.md, "Pull Requests — Merge Checklists"):
1. The body has a Pre-merge and a Post-merge checklist section.
2. No live-state command (gcloud create/update/..., scp, ssh with a mutating remote command, kubectl apply,
   docker compose up, artisan migrate, SQL writes, ...) appears in code outside those sections.
3. A checklist section holding commands uses the large bold header: ## ⚠️ **PRE-MERGE: RUN THESE COMMANDS**.
4. Checklists give the complete command set: no "e.g.", "etc.", "as usual", "see README", and every
   <placeholder> inside a command block carries a # comment saying where the value comes from.
5. Each checklist puts its commands in one fenced block, or one block that runs a complete script. Commands that are
   unsafe to group may have their own block, with a "Separate: <reason>" line before it. An unexplained extra block,
   or a live-state command given only in inline code, fails.
6. Anywhere in the body, three or more one-command shell blocks in a row fail, even with a short paragraph or a
   sub-heading between them. A "Separate: <reason>" line, an H1/H2 or a longer explanation ends the row.
"""
import re
import shlex
import sys

HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
CHECKLIST = re.compile(r"\b(pre|post)[- ]merge\b", re.I)
LOUD = re.compile(r"\*\*.*RUN THESE COMMANDS.*\*\*")
VAGUE = re.compile(r"\be\.g\.|\betc\b\.?|\bas usual\b|\bsee (the )?readme\b", re.I)
SEPARATE = re.compile(r"^\W*separate\W*:\W*\w", re.I)
SHELL_FENCE = re.compile(r"^(?:`{3,}|~{3,})\s*(?:bash|sh|shell|zsh|console)?\s*$", re.I)
MAX_ROW = 2  # one-command blocks allowed in a row
SHORT_TEXT = 60  # words between two blocks that still count as "in a row"
PLACEHOLDER = re.compile(r"<[A-Za-z][\w .:/-]*>")

# gcloud: a mutating verb anywhere after the command group (so "gcloud run services describe" is fine).
GCLOUD_VERBS = {
    "create", "update", "delete", "deploy", "patch", "replace", "run", "execute", "import", "restore",
    "resize", "start", "stop", "reset", "enable", "disable", "apply", "set", "add-iam-policy-binding",
    "remove-iam-policy-binding", "set-iam-policy", "add", "remove", "cancel", "promote", "failover",
    "attach", "detach", "move", "copy", "cp", "mv", "rm", "rsync", "submit", "rollback", "upgrade",
}
OTHER = [
    re.compile(r"^scp\b"),
    re.compile(r"^kubectl\s+(apply|delete|create|patch|replace|scale|edit|set|rollout\s+restart|drain|cordon)\b"),
    re.compile(r"^docker(\s+compose|-compose)?\s+(up|down|restart|stop|start|rm|run|pull|push|kill|exec)\b"),
    re.compile(r"^(php\s+)?artisan\s+(migrate|db:seed|db:wipe|queue:(restart|flush|retry|clear)|down|up|"
               r"cache:clear|config:(cache|clear)|horizon:(terminate|clear)|tinker)\b"),
    re.compile(r"^terraform\s+(apply|destroy|import|state\s+(rm|mv))\b"),
    re.compile(r"^(sudo\s+)?systemctl\s+(restart|start|stop|enable|disable|reload|daemon-reload|mask)\b"),
    re.compile(r"^gh\s+(api\s+.*(-X|--method)\s*(POST|PUT|PATCH|DELETE)|repo\s+(archive|delete|rename|edit)|"
               r"secret\s+set|variable\s+set|workflow\s+(run|enable|disable)|release\s+create|pr\s+merge)\b"),
    re.compile(r"^(redis|valkey)-cli\b.*\b(DEL|FLUSHALL|FLUSHDB|SET|LPUSH|RPUSH|EXPIRE|UNLINK)\b", re.I),
    re.compile(r"^(UPDATE|DELETE|INSERT|ALTER|DROP|CREATE|TRUNCATE|GRANT|REVOKE)\b"),
    re.compile(r"^(sudo\s+)?(rm|mv|cp|tee|sed\s+-i|chmod|chown|crontab\s+-[er])\b"),
]


def segments(command):
    """Split a shell line on ; && || | so each piece can be checked on its own."""
    return [s.strip() for s in re.split(r"&&|\|\||;|\|", command) if s.strip()]


def is_live(command):
    command = re.sub(r"^\s*(\$|#|>)\s+", "", command.strip())
    for seg in segments(command):
        if seg.startswith("gcloud "):
            words = [w for w in seg.split() if not w.startswith("-")][1:]
            words = [w for w in words if w not in ("alpha", "beta")]
            if GCLOUD_VERBS & set(words[1:]):
                return True
        elif seg.startswith("ssh "):
            try:
                parts = shlex.split(seg)
            except ValueError:
                parts = seg.split()
            # ssh [opts] host 'remote command': check the remote command the same way.
            args, i = parts[1:], 0
            while i < len(args) and args[i].startswith("-"):
                i += 2 if args[i] in ("-o", "-i", "-p", "-l", "-J", "-F") else 1
            remote = " ".join(args[i + 1:])
            if remote and (is_live(remote) or re.search(r"\b(compose\s+up|restart|sed\s+-i)\b|>", remote)):
                return True
        elif any(p.search(seg) for p in OTHER):
            return True
    return False


def parse(body):
    """Yield (line_no, section_heading, heading_level, text, block) for every line.

    block is the line number of the opening fence, or 0 outside fenced code.
    """
    heading, level, fence, block = "", 0, None, 0
    for n, line in enumerate(body.splitlines(), 1):
        stripped = line.strip()
        if fence:
            if stripped.startswith(fence):
                fence = None
                continue
            yield n, heading, level, line, block
            continue
        if stripped.startswith(("```", "~~~")):
            fence, block = stripped[:3], n
            continue
        if m := HEADING.match(stripped):
            level, heading = len(m[1]), m[2]
            continue
        yield n, heading, level, line, 0


def one_command_rows(body):
    """Return lists of opening-fence line numbers for each row of too many one-command shell blocks."""
    rows, row, words, fence = [], [], 0, None
    for n, line in enumerate(body.splitlines(), 1):
        stripped = line.strip()
        if fence:
            if not stripped.startswith(fence):
                content.append(stripped)
                continue
            fence = None
            # A command continued with a trailing backslash is still one command.
            commands = [c for c in "\n".join(content).replace("\\\n", " ").splitlines() if c.strip()]
            if shell and len(commands) == 1:
                if words > SHORT_TEXT:
                    rows.append(row)
                    row = []
                row.append(start)
            elif shell:
                rows.append(row)
                row = []
            words = 0
        elif stripped.startswith(("```", "~~~")):
            fence, start, content, shell = stripped[:3], n, [], bool(SHELL_FENCE.match(stripped))
        elif SEPARATE.search(stripped) or ((m := HEADING.match(stripped)) and len(m[1]) <= 2):
            rows.append(row)
            row, words = [], 0
        else:
            words += len(stripped.split())
    return [r for r in rows + [row] if len(r) > MAX_ROW]


def check(body):
    errors, seen = [], set()
    blocks, inline = {"pre": [], "post": []}, {"pre": [], "post": []}
    unexplained, separate = {"pre": [], "post": []}, {"pre": False, "post": False}
    for n, heading, level, text, in_code in parse(body):
        section = CHECKLIST.search(heading)
        if section:
            seen.add(section[1].lower())
        commands = [text] if in_code else re.findall(r"`([^`]+)`", text)
        live = [c for c in commands if is_live(c)]
        if not section:
            errors += [f"line {n}: command outside the checklists, move it into one: {c.strip()}" for c in live]
            continue
        kind = section[1].lower()
        if in_code and text.strip() and in_code not in blocks[kind]:
            if blocks[kind] and not separate[kind]:
                unexplained[kind].append(in_code)
            blocks[kind].append(in_code)
            separate[kind] = False
        if not in_code:
            separate[kind] = separate[kind] or bool(SEPARATE.search(text))
            inline[kind] += [(n, c) for c in live]
        if in_code and text.strip() and not (level <= 2 and LOUD.search(heading)):
            errors.append(f"line {n}: commands under '{heading}' need the large bold header, "
                          f"'## ⚠️ **{section[1].upper()}-MERGE: RUN THESE COMMANDS**'")
        if m := VAGUE.search(text):
            errors.append(f"line {n}: '{m[0]}' in a checklist; give the complete command set")
        if in_code and PLACEHOLDER.search(text) and "#" not in text.split(PLACEHOLDER.search(text)[0], 1)[1]:
            errors.append(f"line {n}: placeholder {PLACEHOLDER.search(text)[0]} needs a # comment saying "
                          f"where the value comes from")
    for kind in ("pre", "post"):
        if unexplained[kind]:
            errors.append(f"line {unexplained[kind][0]}: the {kind.title()}-merge checklist has extra command blocks "
                          f"(lines {', '.join(map(str, unexplained[kind]))}); chain them into one block or one complete "
                          f"shell script, or, if grouping is unsafe, put 'Separate: <reason>' on the line before the block")
        if not blocks[kind]:
            errors += [f"line {n}: put this {kind.title()}-merge command in a fenced block: {c.strip()}"
                       for n, c in inline[kind]]
    errors += [f"line {row[0]}: {len(row)} one-command blocks in a row (lines {', '.join(map(str, row))}); chain them "
               f"with && in one block" for row in one_command_rows(body)]
    missing = [f"missing the {kind.title()}-merge checklist section (write 'None' if empty)"
               for kind in ("pre", "post") if kind not in seen]
    return list(dict.fromkeys(missing + errors))


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "-"
    body = sys.stdin.read() if path == "-" else open(path, encoding="utf-8").read()
    errors = check(body)
    if not errors:
        print("pr-checklist: OK")
        return 0
    print("pr-checklist: the PR description breaks the merge-checklist rules:\n")
    for error in errors:
        print(f"  - {error}")
    print("\nFix the description, then re-run this check: gh run rerun <run-id> --failed")
    return 1


if __name__ == "__main__":
    sys.exit(main())
