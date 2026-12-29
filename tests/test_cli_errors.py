"""Mistakes at the command line should give a short message, never a traceback."""

import pytest
from click.testing import CliRunner

from pii_scrubber.cli import main

JUNK = bytes(range(128, 256)) * 20


def fails(*args):
    result = CliRunner().invoke(main, [str(a) for a in args])
    assert result.exit_code in (1, 2)
    assert isinstance(result.exception, SystemExit), repr(result.exception)
    assert "Error: " in result.output
    return result.output


@pytest.mark.parametrize("command", ["scrub", "redact"])
@pytest.mark.parametrize("name", ["bad.pdf", "bad.docx", "bad.png", "bad.txt", "bad.json", "bad.csv", "bad.xyz", "bad"])
def test_unreadable_files(tmp_path, command, name):
    path = tmp_path / name
    path.write_bytes(JUNK)
    fails(command, "--no-ner", path)
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize("command", ["scrub", "redact"])
def test_invalid_json_says_so(tmp_path, command):
    path = tmp_path / "a.json"
    path.write_text("{oops")
    assert "not valid JSON" in fails(command, "--no-ner", path)


@pytest.mark.parametrize("command", ["scrub", "redact"])
def test_output_folder_that_does_not_exist(tmp_path, command):
    path = tmp_path / "a.txt"
    path.write_text("Mail a@example.com")
    fails(command, "--no-ner", path, "-o", tmp_path / "missing" / "a.txt")


@pytest.mark.parametrize("args", [
    ["scrubb", "a.txt"], ["--bogus"], ["redact"], ["redact", "missing.pdf"], ["redact", "."],
    ["update", "extra"], ["uninstall", "--force"],
    ["web", "--port", "abc"], ["web", "--port", "99999"], ["web", "--port", "-1"],
])
def test_wrong_arguments(args):
    fails(*args)
