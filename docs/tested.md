---
title: Test results
section: Guides
description: How much PII Scrubber removed from open test datasets, and what it missed.
---
Version 0.5.1 was run on open datasets made for testing. They hold invented people or old test forms, not your kind
of document, so treat the numbers as a guide. Fixes were made after studying misses in the same data, which makes
them likely higher than you would see on new files.

## Text

About 52,700 short texts.

| Kind | Fully removed |
|---|---|
| Email addresses, phone numbers, social security numbers, web addresses | 92 to 93% |
| Names | 91 to 92% |
| US street addresses | 87% |
| Company names | 87% |

In a separate check of 4,706 card numbers, the digits of every one were removed.

## Signatures

87 scanned pages with 152 signatures.

| Page | Fully covered | Partly | Missed |
|---|---|---|---|
| Letters | 24 | 5 | 20 |
| Tax forms | 32 | 3 | 10 |
| Lease forms | 4 | 13 | 35 |
| Cheques | 0 | 0 | 6 |

It also put 24 boxes where there was no signature, mostly on tax forms.

## Removed when it should not be

Name detection often blacks out words that are not personal data, such as form headings and department names. Read
the result before you share it.

## The datasets

- [PII data detection essays](https://www.kaggle.com/datasets/dileepjayamal/pii-detect-gpt3-5-synthetic-data-8k)
  by dileepjayamal (Apache 2.0)
- [Synthetic PII training data](https://www.kaggle.com/datasets/ghazialshameery/synthetic-dataset-for-pii-detection) by
  ghazialshameery (MIT)
- [SignverOD](https://www.kaggle.com/datasets/victordibia/signverod) signature pages (CC0)
