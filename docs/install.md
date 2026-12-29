---
title: Install
section: Get started
description: Install, update and remove PII Scrubber on macOS, Linux and Windows.
---
<div class="note" markdown="1">
What you need

About 500 MB of free disk space. The first time you scrub an image or scanned PDF, it downloads the part that reads
images, about 300 MB more. The installer brings its own Python.
</div>

## macOS, Linux or WSL

```bash
curl -fsSL https://raw.githubusercontent.com/CharleyRutledge/pii-scrubber/main/install.sh | bash
```

## Windows

Run this in PowerShell:

```powershell
irm https://raw.githubusercontent.com/CharleyRutledge/pii-scrubber/main/install.ps1 | iex
```

## What the installer does

It puts PII Scrubber, a private copy of Python and the language model in one folder, then adds the `pii-scrubber`
command to your PATH. The folder is `~/.local/share/pii-scrubber` on macOS and Linux, and
`%LOCALAPPDATA%\pii-scrubber` on Windows. You can read the scripts first:
[install.sh](https://github.com/{{ site.repository }}/blob/main/install.sh) and
[install.ps1](https://github.com/{{ site.repository }}/blob/main/install.ps1).

## Update

```bash
pii-scrubber update
```

Running the install line again also updates, and does not leave a second copy. Close PII Scrubber first. If you also
have a copy from pip, the installer tells you where it is.

## Remove

```bash
pii-scrubber uninstall
```

It shows what it will delete and asks first. Your own files are not touched.

## With pip

If you already have Python 3.10 or newer, or want to use it from your own code, install it from
[PyPI](https://pypi.org/project/pii-scrubber/):

```bash
pip install pii-scrubber
```

The first time you open the page, it downloads the language model once, about 12 MB. To read images from your own code, use
`pip install "pii-scrubber[ocr]"`. Update and remove it with pip too.

## If name detection does not start on Windows

Smart App Control or a company policy can block part of the language model. Run `pii-scrubber doctor` to check.
Emails, phone numbers and IDs are still removed without it.
