---
title: Commands
section: Reference
description: Every PII Scrubber command and option.
---
| Command | What it does |
|---|---|
| `pii-scrubber` | Open the drag-and-drop page |
| `pii-scrubber web --port 9000` | Use another port. Add `--no-browser` to not open the browser |
| `pii-scrubber redact <file>` | Write a clean copy in the same format |
| `pii-scrubber scrub <file>` | Print the clean text and what was found |
| `pii-scrubber doctor` | Check that name detection works |
| `pii-scrubber update` | Get the newest version |
| `pii-scrubber uninstall` | Remove PII Scrubber |
| `pii-scrubber --version` | Show your version |

## Options for redact and scrub

| Option | What it does |
|---|---|
| `-o <file>` | Choose where to write the result |
| `--no-ner` | Skip name detection, which is faster |
| `--no-ocr` | Skip scanning images inside PDFs (`redact` only) |
| `--open` | Open the result when it is ready |

## Settings

| Variable | What it does |
|---|---|
| `PII_SCRUBBER_MAX_MB` | Largest file the page accepts, 100 by default |
