---
title: Overview
section: Get started
description: Remove names, emails, phone numbers and IDs from documents and images. Everything runs on your computer.
heading: Remove personal information before you share a file
---
PII Scrubber takes names, emails, phone numbers and IDs out of documents and images. It runs on your computer,
and your files are never uploaded.
{: .lead}

<figure class="demo">
<div class="letter">
<p>Dear <mark>Laura Bennett</mark>,</p>
<p>Thank you for your call on 3 March. We will send your statement to <mark>laura.bennett@example.com</mark> and ring you on <mark>085 555 0142</mark> once it is ready.</p>
<p>Your refund goes to this account: <mark>IE29 AIBK 9311 5212 3456 78</mark>.</p>
<p>Kind regards,<br><mark>Tom Fletcher</mark></p>
</div>
<figcaption><span>A made-up letter. The blacked-out parts are what PII Scrubber removed from it as a PDF.</span><button class="peek" type="button" aria-pressed="false" hidden>Show original</button></figcaption>
</figure>

<div class="note" markdown="1">
Updating from 0.5.2 or earlier?

Older versions left personal data in parts of a file you don't see, such as a PDF's author or a Word header. Run
`pii-scrubber update`, then redact files you have already shared again.
</div>

## Watch it work

<video controls preload="none" width="1200" height="750" style="max-width:100%;height:auto;border:1px solid var(--line);border-radius:12px" poster="{{ '/assets/tour.png' | relative_url }}">
  <source src="{{ '/assets/tour.mp4' | relative_url }}" type="video/mp4">
  <a href="{{ '/assets/tour.mp4' | relative_url }}">Download the video</a>
</video>

About a minute, with no sound: files dragged into the app, then examples from open test datasets. Everyone in it is made up.
[How well it did on those datasets]({{ site.baseurl }}/tested/).

## Install it

On macOS, Linux or WSL:

```bash
curl -fsSL https://raw.githubusercontent.com/CharleyRutledge/pii-scrubber/main/install.sh | bash
```

On Windows, in PowerShell:

```powershell
irm https://raw.githubusercontent.com/CharleyRutledge/pii-scrubber/main/install.ps1 | iex
```

Then type `pii-scrubber`. You don't need Python or admin rights. See [Install]({{ site.baseurl }}/install/) for the details.

## How it works

<div class="cards">
<div class="card"><h3>Drag files in</h3><p>PDF, Word, text, HTML, CSV, JSON and images, including scans and screenshots.</p></div>
<div class="card"><h3>Check the result</h3><p>You see what was removed before you download the clean copy.</p></div>
<div class="card"><h3>Same format back</h3><p>A PDF stays a PDF and a Word file stays a Word file.</p></div>
<div class="card"><h3>Works offline</h3><p>No account needed. After a one-time download for reading images, it needs no internet connection.</p></div>
</div>

No scrubber catches everything, so always read the result before you share it. See [Limits]({{ site.baseurl }}/limits/).
