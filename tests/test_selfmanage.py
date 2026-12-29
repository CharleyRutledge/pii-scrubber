import sys

import pytest
from click.testing import CliRunner

from pii_scrubber import selfmanage
from pii_scrubber.cli import main


@pytest.mark.parametrize("command", ["update", "uninstall"])
def test_pip_installs_are_left_to_pip(command, monkeypatch):
    monkeypatch.setattr(selfmanage, command, lambda: pytest.fail("should not run"))
    result = CliRunner().invoke(main, [command])
    assert result.exit_code == 1
    assert "pip" in result.output


@pytest.fixture(autouse=True)
def not_open(monkeypatch):
    monkeypatch.setattr("pii_scrubber.web.already_running", lambda port=8765: False)


@pytest.fixture
def script_install(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    env = tmp_path / ".local/share/pii-scrubber/tools/pii-scrubber"
    env.mkdir(parents=True)
    monkeypatch.setattr(sys, "prefix", str(env))
    command = tmp_path / ".local/bin/pii-scrubber"
    command.parent.mkdir()
    command.symlink_to(env / "bin/pii-scrubber")
    return tmp_path


@pytest.mark.skipif(sys.platform == "win32", reason="Windows hands over to PowerShell")
def test_uninstall_asks_first_then_removes_only_its_own_files(script_install):
    root = script_install / ".local/share/pii-scrubber"
    assert CliRunner().invoke(main, ["uninstall"], input="n\n").exit_code == 1
    assert root.exists()

    assert CliRunner().invoke(main, ["uninstall"], input="y\n").exit_code == 0
    assert not root.exists()
    assert not (script_install / ".local/bin/pii-scrubber").is_symlink()
    assert (script_install / ".local/bin").is_dir()


@pytest.mark.skipif(sys.platform == "win32", reason="Windows hands over to PowerShell")
def test_update_runs_the_installer_and_reports_failure(script_install, monkeypatch):
    marker = script_install / "ran"
    (script_install / "install.sh").write_text(f"touch '{marker}'\n")
    monkeypatch.setenv("PII_SCRUBBER_INSTALLER", f"file://{script_install}/install")
    assert CliRunner().invoke(main, ["update"]).exit_code == 0
    assert marker.exists()

    monkeypatch.setenv("PII_SCRUBBER_INSTALLER", f"file://{script_install}/missing")
    assert CliRunner().invoke(main, ["update"]).exit_code != 0


def test_windows_handover_does_not_pass_on_powershell_7_modules(monkeypatch):
    calls = []
    monkeypatch.setenv("PSModulePath", "C:/Program Files/PowerShell/7/Modules")
    monkeypatch.setattr(selfmanage.subprocess, "Popen", lambda args, **kw: calls.append((args, kw)))
    selfmanage._run_in_new_window("Invoke-Expression $s")
    (args, kwargs), = calls
    assert args[0] == "powershell.exe"
    assert "PSMODULEPATH" not in {k.upper() for k in kwargs["env"]}
    assert "PATH" in {k.upper() for k in kwargs["env"]}


@pytest.mark.parametrize("args", [["update"], ["uninstall", "--yes"]])
def test_refuses_to_change_the_program_while_it_is_open(args, script_install, monkeypatch):
    monkeypatch.setattr("pii_scrubber.web.already_running", lambda port=8765: True)
    monkeypatch.setattr(selfmanage, args[0], lambda: pytest.fail("should not run"))
    result = CliRunner().invoke(main, args)
    assert result.exit_code == 1
    assert "is open" in result.output
