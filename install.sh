#!/bin/sh
# PII Scrubber installer for macOS and Linux.
#
#   Install or update:  curl -fsSL https://raw.githubusercontent.com/CharleyRutledge/pii-scrubber/main/install.sh | bash
#   Uninstall:          pii-scrubber uninstall
#
# No admin rights and no existing Python needed. Everything goes in
# ~/.local/share/pii-scrubber, plus one command in ~/.local/bin.

set -eu

ROOT="${XDG_DATA_HOME:-$HOME/.local/share}/pii-scrubber"
BIN="$HOME/.local/bin"
UV_INSTALLER="https://github.com/astral-sh/uv/releases/latest/download/uv-installer.sh"
PACKAGE="${PII_SCRUBBER_PACKAGE:-pii-scrubber>=0.5}"
MODEL="en_core_web_sm @ https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl"

say() { printf '%s\n' "$*"; }
fail() { printf 'Error: %s\n' "$*" >&2; exit 1; }

fetch() {
    if command -v curl >/dev/null 2>&1; then
        curl -fsSL "$1" -o "$2"
    elif command -v wget >/dev/null 2>&1; then
        wget -qO "$2" "$1"
    else
        fail "curl or wget is required."
    fi
}

# True while the program is open. "pii-scrubber update" runs this script itself, so it is ignored.
is_open() {
    ps -axww -o command= 2>/dev/null | ROOT="$ROOT" awk '
        index($0, ENVIRON["ROOT"] "/tools/") && !/ update$/ { found = 1 }
        END { exit !found }'
}

other_copies() {
    old_ifs=$IFS
    IFS=:
    for dir in $PATH; do
        if [ "$dir" != "$BIN" ] && [ -x "$dir/pii-scrubber" ]; then
            say "Note: there is another copy at $dir/pii-scrubber. To keep only this one, run: pip uninstall pii-scrubber"
        fi
    done
    IFS=$old_ifs
}

uninstall() {
    if is_open; then fail "PII Scrubber is open. Press Ctrl+C in its terminal, then try again."; fi
    target=$(readlink "$BIN/pii-scrubber" 2>/dev/null || true)
    case "$target" in
        "$ROOT"/*) rm -f "$BIN/pii-scrubber" ;;
    esac
    rm -rf "$ROOT"
    say "PII Scrubber has been removed."
}

install() {
    case "$(uname -s)" in
        Darwin | Linux) ;;
        *) fail "this script supports macOS and Linux. On Windows, use install.ps1 in PowerShell." ;;
    esac

    if is_open; then fail "PII Scrubber is open. Press Ctrl+C in its terminal, then try again."; fi

    mkdir -p "$ROOT" "$BIN"
    TMP=$(mktemp -d "$ROOT/tmp.XXXXXX")
    trap 'rm -rf "$TMP"' EXIT
    trap 'exit 1' HUP INT TERM

    export UV_TOOL_DIR="$ROOT/tools"
    export UV_TOOL_BIN_DIR="$BIN"
    export UV_PYTHON_INSTALL_DIR="$ROOT/python"
    export UV_CACHE_DIR="$TMP/cache"

    say "Installing PII Scrubber. This can take a minute or two..."

    if command -v uv >/dev/null 2>&1; then
        UV=$(command -v uv)
    else
        fetch "$UV_INSTALLER" "$TMP/uv-installer.sh" || fail "could not download the uv package manager from github.com."
        UV_UNMANAGED_INSTALL="$TMP/uv" sh "$TMP/uv-installer.sh" >"$TMP/uv.log" 2>&1 || {
            cat "$TMP/uv.log" >&2
            fail "could not set up the uv package manager."
        }
        UV="$TMP/uv/uv"
    fi

    # The PDF library asks for page-layout models that PII Scrubber never uses, so they are left out.
    never='; sys_platform == "never"'
    printf '%s\n' "pymupdf-layout $never" "pymupdf4llm $never" >"$TMP/leave-out.txt"

    # Image reading is downloaded when first needed. Keep it if this copy already has it.
    set -- --with "$MODEL"
    if ls -d "$ROOT"/tools/pii-scrubber/lib/python*/site-packages/rapidocr >/dev/null 2>&1; then
        set -- "$@" --with "rapidocr>=3.0" --with "onnxruntime>=1.17"
    else
        printf '%s\n' "onnxruntime $never" "networkx $never" >>"$TMP/leave-out.txt"
    fi

    "$UV" tool install --quiet --force --python 3.12 --managed-python --overrides "$TMP/leave-out.txt" "$@" "$PACKAGE" ||
        fail "installation failed (details above)."

    version=$("$BIN/pii-scrubber" --version) || fail "PII Scrubber was installed but does not start."
    say ""
    say "Installed: $version"
    other_copies

    case ":$PATH:" in
        *":$BIN:"*)
            say "Start it with:  pii-scrubber"
            ;;
        *)
            "$UV" tool update-shell --quiet >/dev/null 2>&1 || say "Note: add $BIN to your PATH."
            say "Open a new terminal, then start it with:  pii-scrubber"
            ;;
    esac
}

# Called on the last line so a partly downloaded script does nothing.
main() {
    case "${1:-}" in
        "") install ;;
        --uninstall) uninstall ;;
        *) fail "unknown option: $1 (the only option is --uninstall)" ;;
    esac
}

main "$@"
