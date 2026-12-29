# pii-scrubber

[![PyPI version](https://img.shields.io/pypi/v/pii-scrubber?logo=pypi&logoColor=white)](https://pypi.org/project/pii-scrubber/)
[![Python versions](https://img.shields.io/pypi/pyversions/pii-scrubber?logo=python&logoColor=white)](https://pypi.org/project/pii-scrubber/)
[![License: MIT](https://img.shields.io/pypi/l/pii-scrubber)](https://github.com/CharleyRutledge/pii-scrubber/blob/main/LICENSE)
[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-support-ffdd00?logo=buy-me-a-coffee&logoColor=black)](https://buymeacoffee.com/m61v0m5kun)

Remove personal information (names, emails, phone numbers, IDs, addresses...)
from documents and images **before** you paste or upload them somewhere else.

**Everything runs on your computer.** No telemetry, and your files are never uploaded.

![Three made-up files are dragged into PII Scrubber and come back with names, card numbers and a signature blacked out](https://raw.githubusercontent.com/CharleyRutledge/pii-scrubber/main/docs/assets/tour.gif)

[Watch the full video](https://charleyrutledge.github.io/pii-scrubber/) · [How well it did on open datasets](https://charleyrutledge.github.io/pii-scrubber/tested/)

## Quick start

**macOS and Linux**

```bash
curl -fsSL https://raw.githubusercontent.com/CharleyRutledge/pii-scrubber/main/install.sh | bash
```

**Windows (PowerShell)**

```powershell
irm https://raw.githubusercontent.com/CharleyRutledge/pii-scrubber/main/install.ps1 | iex
```

No Python or admin rights needed. Then run:

```bash
pii-scrubber
```

Your browser opens a page. Then:

1. **Drag your files onto the box** (or click it to choose them).
2. **Wait a moment** while they're scrubbed.
3. **Check the preview and click Download.**

**Updating from 0.5.2 or earlier?** Older versions left personal data in parts of a file you don't see, such as a PDF's
author or a Word header. Run `pii-scrubber update`, then redact files you have already shared again.

To update, run `pii-scrubber update`. To remove it, run `pii-scrubber uninstall`.
See [the docs](https://charleyrutledge.github.io/pii-scrubber/) for more.

**Already have Python 3.10+?** `pip install pii-scrubber` works too. The first run then
downloads a small language model once (about 12 MB); after that it works offline. If the
download isn't possible, it still removes emails, phone numbers and IDs, and tells you.
The first image or scanned PDF also downloads the part that reads images (about 300 MB on disk).

**Works with:** PDF, Word (.docx), text, Markdown, HTML, CSV, JSON, and images
(PNG, JPG, WEBP, BMP, TIFF, GIF), including scanned pages and screenshots.
It also removes signatures, card and bank details, US addresses and labelled ID numbers. See
[what it finds](https://charleyrutledge.github.io/pii-scrubber/detects/).

Hidden parts of a file are cleaned too: the author, comments, links, attachments, headers and tracked changes.

Large images are handled automatically, and results keep the original quality and format.

> **No scrubber catches everything.** Always look over the result before you share it.
> See [known limitations](https://github.com/CharleyRutledge/pii-scrubber/blob/main/docs/REFERENCE.md#known-limitations).

## Command line

```bash
pii-scrubber redact report.pdf     # writes report_redacted.pdf
pii-scrubber scrub notes.txt       # prints the cleaned text and counts
pii-scrubber redact report.pdf --no-ner   # skip name detection (faster)
```

`pii-scrubber web --port 9000` picks another port; `pii-scrubber doctor` checks name detection.

## Python

Install with `pip install pii-scrubber`, then:

```python
from pii_scrubber import scrub, redact_file

scrub("Mail Jane Doe at jane@example.com").text   # "Mail [PERSON] at [EMAIL]"
redact_file("contract.docx")                      # writes contract_redacted.docx
```

Pass `use_ner=False` to skip name detection.

## More

- [What is detected, and known limitations](https://github.com/CharleyRutledge/pii-scrubber/blob/main/docs/REFERENCE.md)
- [Command-line walkthrough](https://github.com/CharleyRutledge/pii-scrubber/blob/main/docs/USAGE_WALKTHROUGH.md) · [Changelog](https://github.com/CharleyRutledge/pii-scrubber/blob/main/CHANGELOG.md)
- Contributing: [CONTRIBUTING.md](https://github.com/CharleyRutledge/pii-scrubber/blob/main/CONTRIBUTING.md) (`pip install -e ".[dev]"`, then `pytest`). Found a problem or missed detection? [Open an issue](https://github.com/CharleyRutledge/pii-scrubber/issues/new) (describe it with fake data, never real PII).

[MIT license](https://github.com/CharleyRutledge/pii-scrubber/blob/main/LICENSE)
