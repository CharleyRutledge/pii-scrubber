---
title: Limits
section: Guides
description: What PII Scrubber can miss, so you know what to check.
---
<div class="note" markdown="1">
Always read the result

No scrubber catches everything. Look over each file before you share it.
</div>

- **Local phone numbers without a country code** are only found in the 3-3-4 pattern, such as 085 555 0142. A number written
  as 020 7946 0958 is missed, but +44 20 7946 0958 is found.
- **Names in other languages.** Name detection is trained on English, and is unreliable elsewhere.
- **Driving licence numbers** are not detected.
- **The file name is kept.** `jane_doe.pdf` becomes `jane_doe_redacted.pdf`, so rename it if it says too much.
- **Unclear images.** Handwriting and blurred text may not be read, so they can stay visible. Signatures are only found
  near a label such as "Signature", under a closing such as "Sincerely," or above a printed name. Many signatures on
  cheques and dense forms are missed. See [Test results]({{ site.baseurl }}/tested/).
- **Barcodes and QR codes** are not read, so they stay visible.
- **Sideways text** in a scan that is otherwise upright may be missed.
- **Password-protected PDFs** can't be opened. Save a copy without the password first.
- **Too much removed.** Ordinary words are sometimes taken for a name, and text around a street address can go with it.

The [full list](https://github.com/{{ site.repository }}/blob/main/docs/REFERENCE.md#known-limitations) has the details.

## Tell us what it missed

[Open an issue](https://github.com/{{ site.repository }}/issues/new) and describe it with made-up data. Never post real
personal information.
