"""Update or remove a copy of PII Scrubber that was set up by install.sh / install.ps1."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

INSTALLER_URL = "https://raw.githubusercontent.com/CharleyRutledge/pii-scrubber/main/install"

_FETCH_AND_RUN = (
    'script=$(curl -fsSL "$1" || wget -qO- "$1") || exit 1; '
    'printf "%s\\n" "$script" | sh'
)


def install_root() -> Path:
    """The folder the installers put everything in."""
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "pii-scrubber"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "pii-scrubber"


def installed_by_script() -> bool:
    """False for pip, pipx or source installs, which their own tool manages."""
    return Path(sys.prefix).resolve().is_relative_to(install_root().resolve())


def _installer(suffix: str) -> str:
    return os.environ.get("PII_SCRUBBER_INSTALLER", INSTALLER_URL) + suffix


def _run_in_new_window(command: str) -> None:
    """Windows locks running programs, so wait for this one to exit first.

    PSModulePath is dropped because PowerShell 7 sets it to modules that
    Windows PowerShell, which runs this, cannot load.
    """
    wait = f"Wait-Process -Id {os.getpid()},{os.getppid()} -ErrorAction SilentlyContinue"
    fetch = f"$s = (New-Object Net.WebClient).DownloadString('{_installer('.ps1')}')"
    script = (
        f"{wait}; try {{ {fetch}; {command}; Start-Sleep 5 }} "
        "catch { Write-Host $_ -ForegroundColor Red; Read-Host 'Press Enter to close' }"
    )
    env = {k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"}
    subprocess.Popen(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
        env=env,
        creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
    )


def update() -> int:
    """Run the installer again. Returns an exit code."""
    if sys.platform == "win32":
        _run_in_new_window("Invoke-Expression $s")
        return 0
    return subprocess.run(["sh", "-c", _FETCH_AND_RUN, "sh", _installer(".sh")]).returncode


def uninstall() -> None:
    """Delete the program, its Python and the command."""
    if sys.platform == "win32":
        _run_in_new_window("& ([scriptblock]::Create($s)) -Uninstall")
        return
    root = install_root()
    command = Path.home() / ".local" / "bin" / "pii-scrubber"
    if command.is_symlink() and root in command.readlink().parents:
        command.unlink()
    shutil.rmtree(root)
