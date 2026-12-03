import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location("check_comments", Path(__file__).parent.parent / "tools" / "check_comments.py")
cc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cc)


def test_strips_full_line_and_trailing_comments_but_keeps_strings_and_docstrings():
    src = 'def f():\n    """Doc # not a comment."""\n    # gone\n    x = "# also kept"  # trailing\n    return x\n'
    assert cc.strip_comments(src) == 'def f():\n    """Doc # not a comment."""\n    x = "# also kept"\n    return x\n'


def test_keeps_directives_and_trims_noqa_explanations():
    src = "import os  # noqa: F401 - because reasons\nx = 1  # type: ignore\n"
    assert cc.strip_comments(src) == "import os  # noqa: F401\nx = 1  # type: ignore\n"


def test_repo_source_has_no_comments():
    root = Path(__file__).parent.parent
    assert cc.main([str(root / "src"), str(root / "tests"), str(root / "tools")]) == 0
