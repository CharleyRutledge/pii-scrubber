---
title: Python
section: Reference
description: Use PII Scrubber from your own code.
---
```bash
pip install pii-scrubber
```

## Scrub text

```python
from pii_scrubber import scrub

result = scrub("Mail Jane Doe at jane@example.com")
print(result.text)
```

```text
Mail [PERSON] at [EMAIL]
```

`result.counts` says how many of each kind were found. Pass `use_ner=False` to skip name detection.

## Scrub a file

```python
from pii_scrubber import redact_file

redact_file("contract.docx")
```

This writes `contract_redacted.docx` next to the original. The original is never changed: using it as the output file raises
`ValueError`.
