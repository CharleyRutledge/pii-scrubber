"""Command-line interface: `pii-scrubber scrub <file>` / `pii-scrubber redact <file>`."""

import json
import os
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

import click

from . import selfmanage
from .core import scrub_file
from .diagnostics import (
    check_ner_available,
    open_code_integrity_event_log,
    open_smart_app_control_settings,
)
from .ocr import enable_download
from .open_file import open_with_default_app
from .redact import redact_file


@click.group(invoke_without_command=True)
@click.version_option(package_name="pii-scrubber")
@click.pass_context
def main(ctx: click.Context) -> None:
    """Scrub PII from documents, locally, before you paste/upload them elsewhere.

    Run with no command to open the drag-and-drop page in your browser.
    """
    enable_download(lambda: click.echo("Downloading the part that reads images. This happens once...", err=True))
    if ctx.invoked_subcommand is None:
        ctx.invoke(web)


@contextmanager
def _friendly_errors(path: str):
    """Turn failures caused by the input file or output path into one-line messages."""
    from docx.opc.exceptions import PackageNotFoundError
    from pymupdf import FileDataError

    try:
        yield
    except (FileDataError, PackageNotFoundError):
        raise click.ClickException(
            f"Couldn't open {path}. It may be corrupt, or not really a {Path(path).suffix} file."
        ) from None
    except json.JSONDecodeError as exc:
        raise click.ClickException(f"{path} is not valid JSON: {exc}") from None
    except UnicodeDecodeError:
        raise click.ClickException(
            f"{path} doesn't look like a UTF-8 text file (it may be binary or use another encoding)."
        ) from None
    except ImportError as exc:
        raise click.ClickException(
            f"{exc}\nRun pii-scrubber doctor to find out why, or add --no-ner to skip name detection."
        ) from None
    except (ValueError, OSError, RuntimeError) as exc:
        raise click.ClickException(str(exc)) from None


def _run_scrub(path: str, no_ner: bool, output: str | None, open_after: bool) -> None:
    with _friendly_errors(path):
        result = scrub_file(path, use_ner=not no_ner)
    click.echo(result.text)
    click.echo("", err=True)
    if result.counts:
        click.echo("Found:", err=True)
        for label, count in sorted(result.counts.items()):
            click.echo(f"  {label}: {count}", err=True)
    else:
        click.echo("No PII detected.", err=True)

    out_path: Path | None = None
    if output:
        out_path = Path(output)
    elif open_after:
        fd, name = tempfile.mkstemp(suffix=".txt", prefix="pii-scrubber-")
        os.close(fd)
        out_path = Path(name)

    if out_path is not None:
        with _friendly_errors(path):
            out_path.write_text(result.text, encoding="utf-8")

    if open_after and out_path is not None:
        open_with_default_app(out_path)


@main.command()
@click.argument("path", type=click.Path(exists=True, dir_okay=False))
@click.option("--no-ner", is_flag=True, help="Skip spaCy NER, regex rules only.")
@click.option("-o", "--output", type=click.Path(dir_okay=False), default=None,
              help="Also write the redacted text to this file (scrub always prints to stdout too).")
@click.option("--open", "open_after", is_flag=True,
              help="Open the redacted text (written to --output, or a temp file if "
                   "--output wasn't given), prompting you to choose which app to "
                   "open it with (Windows) or the OS default app (macOS/Linux).")
def scrub(path: str, no_ner: bool, output: str | None, open_after: bool) -> None:
    """Print PII-redacted text extracted from PATH, plus a summary count."""
    _run_scrub(path, no_ner, output, open_after)


@main.command()
@click.argument("path", type=click.Path(exists=True, dir_okay=False))
@click.option("-o", "--output", type=click.Path(dir_okay=False), default=None,
              help="Output path (default: <name>_redacted<ext> next to the original).")
@click.option("--no-ner", is_flag=True, help="Skip spaCy NER, regex rules only.")
@click.option("--ocr/--no-ocr", default=True, show_default=True,
              help="OCR embedded PDF images (scans, photos, screenshots) and black out "
                   "just the PII in them. On by default; --no-ocr to skip for speed.")
@click.option("--open", "open_after", is_flag=True,
              help="Once written, prompt you to choose which app to open the "
                   "redacted file with (Windows) or the OS default app (macOS/Linux).")
def redact(path: str, output: str | None, no_ner: bool, ocr: bool, open_after: bool) -> None:
    """Write a redacted copy of PATH in its original file format."""
    with _friendly_errors(path):
        out_path = redact_file(path, output_path=output, use_ner=not no_ner, ocr=ocr, open_after=open_after)
    click.echo(f"Wrote {out_path}")


@main.command()
@click.option("--port", type=click.IntRange(0, 65535), default=8765, show_default=True, help="Local port to listen on.")
@click.option("--no-browser", is_flag=True, help="Don't open the browser automatically.")
def web(port: int = 8765, no_browser: bool = False) -> None:
    """Open a drag-and-drop page in your browser to scrub files.

    Runs only on this computer (127.0.0.1) - nothing is uploaded anywhere.
    """
    from .web import serve

    serve(port=port, open_browser=not no_browser)


@main.command()
def doctor() -> None:
    """Check whether spaCy NER can actually load in this environment.

    If it's blocked by a Windows Application Control / Smart App Control
    policy (ImportError: DLL load failed... "An Application Control policy
    has blocked this file"), offers to jump straight to the relevant
    Windows settings, rather than making you find them yourself.
    """
    click.echo("Checking spaCy NER availability...")
    result = check_ner_available()

    if result.ok:
        click.echo("OK: " + result.detail)
        return

    click.echo("NOT OK: " + result.detail, err=True)

    if not result.blocked_by_app_control:
        click.echo(
            "\nThis doesn't look like a policy block - looks like a missing "
            "install/model instead. Try:\n"
            "  pip install -e \".[dev]\"\n"
            "  python -m spacy download en_core_web_sm",
            err=True,
        )
        click.echo(
            "\nIn the meantime, --no-ner still works for every rule that "
            "doesn't rely on spaCy (email, phone, national IDs, etc.).",
        )
        return

    click.echo(
        "\nThis is a Windows Application Control policy blocking spaCy's "
        "compiled (unsigned) code from loading - either Smart App Control "
        "or an org-managed WDAC policy, not a bug in pii-scrubber.\n"
        "\n--no-ner sidesteps it entirely (skips spaCy, regex rules still run).",
    )

    if sys.platform != "win32":
        return

    if click.confirm(
        "\nOpen Windows Security's Smart App Control settings page now?",
        default=True,
    ):
        open_smart_app_control_settings()
        click.echo(
            "Opened. If it says \"On\", Microsoft only lets you turn it off "
            "via a full Windows reinstall. If it says \"Evaluation\", you can "
            "turn it off right there. If it's already \"Off\", this is a "
            "WDAC/org policy instead - see the event log option below.",
        )

    if click.confirm(
        "Open Event Viewer at the CodeIntegrity log (shows the exact policy "
        "+ file hash that was blocked)?",
        default=False,
    ):
        open_code_integrity_event_log()


def _refuse_while_open() -> None:
    from .web import already_running

    if already_running():
        raise click.ClickException("PII Scrubber is open. Press Ctrl+C in its terminal, then try again.")


@main.command()
def update() -> None:
    """Get the newest version."""
    if not selfmanage.installed_by_script():
        raise click.ClickException("This copy was installed with pip. Run: pip install --upgrade pii-scrubber")
    _refuse_while_open()
    if sys.platform == "win32":
        click.echo("Updating in a new window.")
    sys.exit(selfmanage.update())


@main.command()
@click.option("--yes", is_flag=True, help="Don't ask first.")
def uninstall(yes: bool) -> None:
    """Remove PII Scrubber from this computer. Your own files are not touched."""
    if not selfmanage.installed_by_script():
        raise click.ClickException("This copy was installed with pip. Run: pip uninstall pii-scrubber")
    _refuse_while_open()
    click.echo(f"This deletes {selfmanage.install_root()} and the pii-scrubber command.")
    if not yes:
        click.confirm("Remove PII Scrubber?", abort=True)
    selfmanage.uninstall()
    click.echo("Finishing in a new window." if sys.platform == "win32" else "PII Scrubber has been removed.")


if __name__ == "__main__":
    sys.exit(main(prog_name="pii-scrubber"))
