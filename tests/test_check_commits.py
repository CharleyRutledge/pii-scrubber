import importlib.util
import subprocess
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location("check_commits", Path(__file__).parent.parent / "tools" / "check_commits.py")
cc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cc)


@pytest.mark.parametrize(
    "msg",
    [
        "Fix bug\n\nCo-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>",
        "Fix bug\n\nco-authored-by: Claude <x@y.z>",
        "Add thing\n\nGenerated with Claude Code",
        "x\n\nClaude-Session: https://claude.ai/code/session_abc",
        "x \N{ROBOT FACE} done",
    ],
)
def test_flags_attribution(msg):
    assert cc.problems_in_message(msg)


@pytest.mark.parametrize("msg", ["Fix the thing", "Co-Authored-By: Jane Doe <jane@example.com>", "Handle Claude-style names in NER"])
def test_allows_plain_messages(msg):
    assert not cc.problems_in_message(msg)


def test_range_check_flags_identity_and_message(tmp_path):
    def git(*a, env=None):
        subprocess.run(["git", *a], cwd=tmp_path, check=True, capture_output=True, env=env)  # noqa: S603, S607

    git("init", "-q")
    git("-c", "user.name=Jane", "-c", "user.email=jane@example.com", "commit", "-q", "--allow-empty", "-m", "ok")
    git("-c", "user.name=Claude", "-c", "user.email=noreply@anthropic.com", "commit", "-q", "--allow-empty", "-m", "ok2")
    import os

    cwd = os.getcwd()
    os.chdir(tmp_path)
    try:
        found = cc.check_range("HEAD")
    finally:
        os.chdir(cwd)
    assert len(found) == 1 and "AI identity" in found[0]
