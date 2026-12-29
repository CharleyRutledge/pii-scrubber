---
title: Privacy
section: Guides
description: What stays on your computer, and when PII Scrubber uses the internet.
---
## Your files

Files are read and scrubbed on your computer and are never uploaded. There is no account and no tracking.

The browser page is served at `127.0.0.1`, which only your computer can open. Uploaded originals are deleted as soon as
they are scrubbed, and the results are deleted when you stop the program.

## When it uses the internet

- Installing and updating download the program from GitHub and PyPI.
- The first image, or PDF with images, downloads the part that reads images from PyPI once. Your file is not sent.
- If you installed with pip, the first run downloads the language model once.
