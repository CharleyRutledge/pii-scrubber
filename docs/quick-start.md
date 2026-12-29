---
title: Quick start
section: Get started
description: Scrub your first file.
---
## Open it

```bash
pii-scrubber
```

A page opens in your browser. Your own computer serves it, so nothing goes online.

## Scrub a file

1. Drag your files onto the box, or click it to choose them.
2. Wait while they are scrubbed. Large images can take a minute.
3. Read the preview, then click Download.

<figure>
<img src="{{ site.baseurl }}/images/app.png" width="1520" height="1418" alt="The PII Scrubber page after scrubbing letter.txt: what was redacted, a download button and a preview of the redacted text">
<figcaption>A made-up letter after scrubbing. In text files, each item is replaced by a label.</figcaption>
</figure>

Press Ctrl+C in the terminal to stop it. The temporary copies are deleted when it stops.

## Or stay in the terminal

```bash
pii-scrubber redact report.pdf
```

This writes `report_redacted.pdf` next to the original.
