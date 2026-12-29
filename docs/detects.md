---
title: What it finds
section: Guides
description: The personal information PII Scrubber looks for, and the files it can read.
---
## Personal information

| Kind | What it covers |
|---|---|
| Names and places | People, locations, organisations and affiliations in English text, the name after "Dear", and firm names such as "Smith, Jones and Kelly" or "Jones Ltd" |
| Contact details | Emails, street addresses, links, social profiles, and phone numbers such as +44 20 7946 0958, 085 555 0142 or (415) 555-0142 |
| National IDs | Formats from 39 countries. Check digits are verified where the format has them |
| Signatures | Handwriting next to a "Signature" label, under a letter's closing or above a printed name, in images and PDFs |
| Money | Credit card numbers with their expiry date and security code, IBANs, BIC codes, and the shop, person and place on bank statement transactions |
| Reference numbers | Numbers after a label such as "Employee ID:", "Account number:" or "Reference number:" |
| Passports | The two machine-readable lines, from any country |
| Health insurance | German KVNR, UK NHS and Ontario health numbers |
| Technical | IP and MAC addresses, and file links that reveal a username |

The [full reference](https://github.com/{{ site.repository }}/blob/main/docs/REFERENCE.md) lists every country and check.

## Files

| Type | What happens |
|---|---|
| PDF | Text is removed, not just covered. Images are scanned. The author, comments, links and attachments are removed, and filled-in forms become normal text |
| Word (`.docx`) | All text, including headers, footnotes, comments and text boxes, and pictures. Links lead nowhere, tracked deletions and the author are removed |
| Text and Markdown | Each item is replaced by a label such as `[EMAIL]` |
| HTML | Text and attributes. Web links, comments and scripts are removed |
| CSV | Cell by cell, with rows and columns kept |
| JSON | Text, field names, and numbers whose field name says what they are |
| Images | PNG, JPG, WEBP, BMP, TIFF and GIF. Items are blacked out and hidden photo data is removed |
