"""Fail if any commit (message, author or committer) credits an AI tool.

Usage:
    python tools/check_commits.py [RANGE]      # default: origin/main..HEAD
    python tools/check_commits.py --message FILE   # for the commit-msg git hook

Used by the pre-commit config and CI so that "Co-Authored-By: Claude",
"Generated with Claude Code", session links, or a Claude author identity
never get into the history.
"""

import re
import subprocess
import sys

MESSAGE_PATTERNS = [
    (re.compile(r"^\s*co-authored-by:.*(claude|anthropic)", re.I | re.M), "Co-Authored-By trailer crediting Claude/Anthropic"),
    (re.compile(r"generated\s+(with|by)\b.*(claude|anthropic)", re.I), "'Generated with/by Claude' line"),
    (re.compile(r"claude\.ai/code|claude-session\s*:", re.I), "Claude session link/trailer"),
    (re.compile("\N{ROBOT FACE}"), "robot emoji attribution"),
]
IDENTITY = re.compile(r"claude|anthropic", re.I)


def problems_in_message(text: str) -> list[str]:
    return [label for pattern, label in MESSAGE_PATTERNS if pattern.search(text)]


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout  # noqa: S603, S607


def check_range(rev_range: str) -> list[str]:
    found = []
    shas = _git("rev-list", rev_range).split()
    for sha in shas:
        message = _git("log", "-1", "--format=%B", sha)
        who = _git("log", "-1", "--format=%an <%ae>|%cn <%ce>", sha).strip()
        for label in problems_in_message(message):
            found.append(f"{sha[:7]}: {label}")
        if IDENTITY.search(who):
            found.append(f"{sha[:7]}: author/committer is an AI identity ({who})")
    return found


def main(argv: list[str]) -> int:
    if argv[:1] == ["--message"]:
        with open(argv[1], encoding="utf-8") as fh:
            found = problems_in_message(fh.read())
    else:
        found = check_range(argv[0] if argv else "origin/main..HEAD")
    if found:
        print("Commit attribution check failed:", *found, sep="\n  ", file=sys.stderr)
        print("\nRemove the AI attribution (commit messages and author must be plain).", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
