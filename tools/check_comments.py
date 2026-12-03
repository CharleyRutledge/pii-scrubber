"""Fail if Python source contains comments; with --fix, remove them.

Docstrings are not comments and are left alone. Tool directives that must
live in a comment (shebang, coding line, noqa, type:, pragma, fmt:) are
allowed. Also flags // comment lines inside the embedded JavaScript in
src/pii_scrubber/web.py.

Usage:
    python tools/check_comments.py [--fix] [PATH ...]   # default: src tests tools
"""

import io
import re
import sys
import tokenize
from pathlib import Path

ALLOWED = re.compile(r"^#(!|\s*-\*-|\s*(noqa|type:|pragma|fmt:|isort:))", re.I)
NOQA = re.compile(r"^#\s*noqa(?::\s*[A-Z0-9, ]+)?", re.I)
JS_COMMENT = re.compile(r"^\s*//")


def _python_comments(source: str) -> list[tokenize.TokenInfo]:
    tokens = tokenize.generate_tokens(io.StringIO(source).readline)
    return [t for t in tokens if t.type == tokenize.COMMENT and not ALLOWED.match(t.string)]


def _trim_noqa(comment: str) -> str:
    match = NOQA.match(comment)
    return match.group(0).rstrip() if match else comment


def find_comments(path: Path) -> list[str]:
    source = path.read_text(encoding="utf-8")
    found = [f"{path}:{t.start[0]}: {t.string.strip()[:60]}" for t in _python_comments(source)]
    found += [f"{path}:{n}: JS comment" for n, line in enumerate(source.splitlines(), 1) if path.name == "web.py" and JS_COMMENT.match(line)]
    return found


def strip_comments(source: str, is_web: bool = False) -> str:
    lines = source.splitlines(keepends=True)
    drop: set[int] = set()
    for tok in _python_comments(source):
        row, col = tok.start
        text = lines[row - 1]
        if not text[:col].strip():
            drop.add(row - 1)
        else:
            lines[row - 1] = text[:col].rstrip() + ("\n" if text.endswith("\n") else "")
    for tok in tokenize.generate_tokens(io.StringIO(source).readline):
        if tok.type == tokenize.COMMENT and NOQA.match(tok.string) and tok.string.strip() != _trim_noqa(tok.string):
            row, col = tok.start
            lines[row - 1] = lines[row - 1][:col] + _trim_noqa(tok.string) + "\n"
    if is_web:
        drop |= {i for i, line in enumerate(lines) if JS_COMMENT.match(line)}
    kept = [line for i, line in enumerate(lines) if i not in drop]
    return re.sub(r"\n{4,}", "\n\n\n", "".join(kept))


def iter_files(paths: list[str]):
    for p in paths:
        path = Path(p)
        yield from (path.rglob("*.py") if path.is_dir() else [path])


def main(argv: list[str]) -> int:
    fix = "--fix" in argv
    paths = [a for a in argv if a != "--fix"] or ["src", "tests", "tools"]
    bad = 0
    for path in iter_files(paths):
        if "check_comments" in path.name:
            continue
        original = path.read_text(encoding="utf-8")
        cleaned = strip_comments(original, is_web=path.name == "web.py")
        if cleaned == original:
            continue
        if fix:
            path.write_text(cleaned, encoding="utf-8")
            print(f"removed comments: {path}")
        else:
            bad += 1
            print(*find_comments(path), sep="\n", file=sys.stderr)
    if bad:
        print("\nComments are not allowed. Run: python tools/check_comments.py --fix", file=sys.stderr)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
