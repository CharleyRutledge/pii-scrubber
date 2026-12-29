# Changelog

## 0.6.0 - 2026-12-29

**Security: earlier versions cleaned the visible text but left personal data in other parts of the file. Redact PDF, Word, HTML and JSON files again if you shared a copy made with an earlier version.**

- **PDF:** the author and other details, comments, form fields, links, bookmarks, attachments, hidden layers, screen-reader text, cropped-out text and photo details are now removed or redacted. Filled-in forms become normal page text.
- **PDF scans** that are turned sideways, cut into strips, stored inside the page or drawn as shapes are now read. An image that can't be read is covered completely. It used to be left visible without a warning.
- **Word:** headers, footers, footnotes, comments, link text and addresses, text boxes, nested tables, tracked changes, pictures and the author are now redacted. Bold, italics and other formatting inside a paragraph are kept.
- **HTML:** attributes, link addresses, encoded characters and words split by tags are now redacted. Comments and scripts are removed.
- **JSON and CSV:** field names and column headings are used to recognise bare numbers, such as a phone number stored without a `+`. Personal data in JSON field names is removed.
- **Images:** every page of a TIFF is kept. Comments inside a JPEG are removed.
- **Much faster:** a 20-page PDF full of names takes about 5 seconds instead of over 50, and a CSV about a tenth of the time.
- **Browser page:** a file that fails is deleted straight away, the temporary folder is also deleted when the terminal window is closed, and pages on other local ports can't use it.
- The redacted copy can no longer replace the original, and a PDF with a password gives a clear message.

## 0.5.2 - 2026-12-29

- **A town written in small letters** is now removed when the same town, capitalised, was read as a person's name. 0.5.1 missed this.

## 0.5.1 - 2026-12-29

- **Bank statements:** the shop or person on each transaction, and the place next to it, are now removed as `PAYEE`, even when name detection doesn't know them.
- **Signatures** are now also found under a letter's closing ("Sincerely,") and above a printed name.
- **Card numbers** followed by an expiry date could be missed completely. They are now removed, with the date and security code.
- **US addresses** with a state and ZIP code, and military addresses (APO, FPO), are now removed.
- **Phone numbers** next to a "Tel:" or "Phone:" label, with an extension, or with an unusual country code are now removed.
- **ID numbers** next to a label such as "Employee ID:" or "Reference number:" are now removed as `ID_NUMBER`.
- **Firm names** such as "Smith, Jones and Kelly" or "Jones Ltd", and the name after "Dear", are now removed.
- **A town written again in small letters** on its own line is now removed with the rest of the address.
- **Long decimals** such as `849.5524480187556` are no longer mistaken for card or ID numbers.

## 0.5.0 - 2026-12-29

- **Security: redacted PDFs no longer contain the original images.** Text in a scan was blacked out on the page, but the unredacted image was still stored inside the file and could be extracted. **Redact scanned PDFs, and PDFs with images, again if you shared a copy made with an earlier version.** The new files are also much smaller.
- **Names in PDFs:** a full name found once is now removed from every page, including where it was missed before.
- **Signatures** next to a "Signature" or "Signed" label are now blacked out, in images and PDFs.
- **PDFs:** every line of a detected block is now removed. Part of it could stay visible before.
- **BIC codes** in a table, away from their label, are now removed.
- **Eircodes** written without a space, such as D02X576, are now removed.
- **PDFs:** redacting a short word such as US no longer blacks out part of words like "usage".
- **Smaller install:** about 430 MB instead of 730 MB with the install script. The part that reads images is downloaded the first time a file needs it, and works offline after that. If it can't be downloaded, you get an error and no file, never a file with its images unchecked.
- **From Python,** image reading is now an extra: `pip install "pii-scrubber[ocr]"`. Without it, images raise `OcrUnavailable`.
- **Faster:** a logo repeated on every page of a PDF is read once.

## 0.4.1 - 2026-12-29

- **International phone numbers** starting with `+` or `00` and a country code are now removed, in any grouping, including when they wrap onto a second line.
- **Addresses:** a street address no longer takes ordinary words around it, or half of a nearby phone number, with it.
- **Overlaps:** when two detections overlap, everything either one found is now removed. Part of the shorter one could be left visible before.
- **One copy at a time:** starting PII Scrubber twice opens the page that is already running. Updating, reinstalling and removing ask you to close it first, and the installer points out other copies, such as one from pip.

## 0.4.0 - 2026-12-29

- **One-line installers** for macOS, Linux and Windows that need no existing Python.
- **New commands:** `pii-scrubber update` and `pii-scrubber uninstall`, for copies set up by the installers.
- **Clear errors:** corrupt, unsupported or non-UTF-8 files, missing output folders and invalid ports now give a one-line message instead of a Python traceback.
- **Aadhaar (India):** numbers are now checked with the correct Verhoeff checksum. Most valid numbers were missed before.
- **Docs site** at https://charleyrutledge.github.io/pii-scrubber/.

## 0.3.0 - 2026-12-03

- **Web UI:** `pii-scrubber` (no arguments) / `pii-scrubber web` opens a local drag-and-drop page. Click-to-choose or drop multiple files; per-file counts, preview, download.
- **One-step install:** PDF, DOCX and image OCR are now default dependencies (`[all]`/`[ocr]` kept as aliases). OCR switched from Tesseract to bundled RapidOCR - no system install. The spaCy model is downloaded automatically on first run, falling back to rules-only detection with a notice if that isn't possible.
- **Images:** standalone image redaction (PNG/JPG/WEBP/BMP/TIFF/GIF). Large images are OCR'd in full-resolution tiles plus a downscaled pass; output keeps the original resolution. EXIF rotation handled; metadata stripped.
- **PDF:** OCR on by default; PII inside embedded/scanned images is boxed precisely instead of blacking out the whole image.
- **Large inputs:** text is scrubbed in line-aligned chunks (previously super-linear); oversize image uploads are auto-fit in the browser; friendly errors for corrupt/binary files.
- **Removed** the path-based `upload`, `list` and `menu` commands and the `~/.pii-scrubber` local storage; drag-and-drop replaces them. `scrub` / `redact` / `doctor` remain for scripting.
- **Python 3.10+** is now required (the code already used 3.10 syntax; 3.9 never actually worked).
- `redact_file(..., stats={})` collects per-label counts.


This documents what pii-scrubber actually covers today, how that coverage
was verified, and what's explicitly still missing. It isn't a
version-by-version release log (see `git log` for that) - it's a status
report, written so a reader doesn't have to reconstruct coverage by
grepping source files.

## Document formats

`scrub_file` / `redact_file` support seven formats, with `redact_file`
preserving the original file structure rather than returning flattened
text:

| Format | Notes |
|---|---|
| `.txt` / `.md` | plain text |
| `.html` / `.htm` | tags/scripts/styles untouched, only visible text redacted |
| `.pdf` | layout/images kept; PII is truly removed (not just covered) via black-box redaction; optional OCR (`ocr=True`) for PII baked into images |
| `.docx` | paragraphs and table cells |
| `.csv` | redacted per cell, rows/columns intact |
| `.json` | string values redacted, keys/numbers/bools untouched |

A CLI (`pii-scrubber scrub` / `pii-scrubber redact`) wraps all of this.
`redact_file(..., open_after=True)` / `pii-scrubber redact --open` launches
the redacted file once written, so you can immediately check the result -
opt-in, since silently launching an app would be surprising in an
unattended script/CI context. `pii-scrubber scrub --open` does the same
for `scrub` (which normally only prints to stdout): it writes the
redacted text to `--output` if given, otherwise a temp file, then opens
that. On Windows this shows the native "How do you want to open this
file?" chooser instead of silently picking the OS default app - added
after a real user preferred to choose the app each time rather than
always get Notepad. macOS/Linux still launch the OS default app (no
scriptable equivalent of that chooser without extra dependencies).

## Languages tested

The regex rules are largely language-agnostic (email, phone, credit card,
national IDs). The NER model (`en_core_web_sm`) is English-only. Tested
directly, across 19 languages and 22 document types (business email,
resume/CV, medical record, legal contract, invoice, customer support
chat, social media post, news article, academic abstract, and more - see
`tools/audit_corpus.py`):

Arabic, Chinese (Simplified), Dutch, English, French, German, Hindi,
Italian, Japanese, Korean, Polish, Portuguese, Russian, Spanish, Swedish,
Thai, Turkish, Vietnamese, plus mixed English+Spanish text.

**Result:** email addresses were reliably redacted in every language
tested. Name/location/organization detection was not - it depends on the
English NER model, which routinely misreads ordinary foreign words as
PERSON or ORGANIZATION (documented per-language in the corpus output) and
just as often misses real names outside English. Treat NER output as
noisy for non-English text; the regex rules (including all national ID
formats below) don't have this limitation.

## PII entity types

| Category | Labels | Detection |
|---|---|---|
| Contact/network | `EMAIL`, `PHONE`, `IP_ADDRESS`, `MAC_ADDRESS`, `URL`, `FILE_PATH`, `SOCIAL_PROFILE` | regex |
| Financial | `CREDIT_CARD`, `IBAN`, `BIC` | regex, Luhn / mod-97; BIC country-code + label validated |
| Structural | `ADDRESS` | regex, bounded context window |
| People/places/orgs | `PERSON`, `LOCATION`, `ORGANIZATION`, `AFFILIATION` | spaCy NER, plus a title-prefixed regex fallback (`Mr./Dr./MRS` + name) for cases NER misses |
| National IDs | 39 countries - see below | regex, checksum-validated where a real algorithm exists |
| Passports | `PASSPORT_MRZ` - any issuing country | regex, ICAO 9303 checksum-validated |
| Health insurance | `DE_KVNR`, `UK_NHS_NUMBER`, `CA_ON_HEALTH` | regex, checksum-validated |

A curated exclusion list (`nonpii_terms.py`) stops common tech/business
jargon (Docker, jQuery, Node.js, Jira, ...) from being misread as
PERSON/ORGANIZATION - found by testing against a real technical resume,
which had 25 false PERSON matches before this fix.

## National ID coverage: 39 countries

| Country | Label | Checksum |
|---|---|---|
| Ireland | `PPS_NUMBER` | letter checksum |
| Ireland (postal code) | `EIRCODE` | format only |
| United Kingdom | `UK_NINO` | format only |
| United States | `SSN` | format only |
| France | `FR_INSEE` | mod 97 |
| Germany | `DE_RVNR` | weighted digit-sum |
| Spain | `ES_NIF` / `ES_NIE` | mod 23 letter lookup |
| Italy | `IT_CODICE_FISCALE` | position-weighted mod 26 |
| Netherlands | `NL_BSN` | elfproef (mod 11) |
| Poland | `PL_PESEL` | weighted mod 10 |
| Sweden | `SE_PERSONNUMMER` | Luhn |
| Norway | `NO_FODSELSNUMMER` | two-stage mod 11 |
| Portugal | `PT_NIF` | weighted mod 11 |
| Russia | `RU_INN` | two-stage weighted mod 11 |
| Turkey | `TR_TCKN` | weighted mod 10 |
| Romania | `RO_CNP` | weighted mod 11 |
| Hungary | `HU_SZEMELYI` | weighted mod 11 |
| Brazil | `BR_CPF` | two-stage weighted mod 11 |
| Canada | `CA_SIN` | Luhn |
| China | `CN_RESIDENT_ID` | ISO 7064 MOD 11-2 |
| South Korea | `KR_RRN` | weighted mod 11 |
| Australia | `AU_TFN` | weighted mod 11 |
| Algeria | `DZ_NIN` | modified Luhn |
| Austria | `AT_SVNR` | weighted mod 11 |
| Greece | `EL_AMKA` | Luhn |
| Mexico | `MX_IMSS` | digital-root weighted sum |
| Estonia | `EE_ISIKUKOOD` | two-scale mod 11 |
| Finland | `FI_HETU` | mod 31 letter lookup |
| Switzerland | `CH_AHV` | EAN-13-style, fixed `756` prefix |
| Israel | `IL_TZ` | Luhn-family |
| Croatia | `HR_OIB` | ISO 7064 MOD 11,10 |
| Latvia | `LV_PERSONAS_KODS` | weighted mod 11 |
| North Macedonia | `MK_EMBG` | weighted mod 11 |
| Belgium | `BE_RRN` | mod 97 |
| Bosnia and Herzegovina | `BA_JMB` | weighted mod 11 |
| Ukraine | `UA_RNOKPP` | weighted mod 11 mod 10 |
| Taiwan | `TW_ID` | letter-weighted positional sum |
| India | `IN_AADHAAR` | Luhn |
| Chile | `CL_RUT` | mod 11, cycling weights |
| Czech Republic / Slovakia | `CZ_SK_RODNE_CISLO` | divisible by 11 |

Every rule above was validated against hundreds of locale-appropriate
synthetic documents generated with [Faker](https://faker.readthedocs.io/)
(`tools/audit_national_ids.py`); where Faker can't produce a real
checksum-valid example for a country, the rule is instead verified with a
hand-computed test vector (`tests/test_national_ids.py`).

## Passports

`PASSPORT_MRZ` detects the two-line Machine Readable Zone printed on
every passport (ICAO 9303 TD3 standard), rather than a per-country
passport-*number* pattern. Passport number formats vary hugely by country
and, as far as could be verified, none of them have a public checksum -
so a "letters + digits" pattern would be far too collision-prone. The MRZ
is identical in structure across every issuing country and carries four
real check digits, verified against ICAO's own published worked example.

## Health insurance IDs

Three countries: Germany (`DE_KVNR`, nested double-Luhn), UK
(`UK_NHS_NUMBER`, weighted mod-11, verified against the NHS Data
Dictionary's published worked example), Ontario/Canada (`CA_ON_HEALTH`,
Luhn). These were the only ones found with a real, publicly documented
checksum after checking Faker's provider set plus targeted research.

## Deliberately NOT implemented

- **Driver's licences.** Researched the UK format (the most
  well-documented one) specifically: it deterministically encodes
  surname/DOB/initials, but its own documentation describes the final
  characters as "computer-generated"/random - no real checksum. US
  licences vary by state with no federal standard and no checksum found
  either. A format-only pattern would reintroduce the same collision risk
  that an early, unwired `_US_PASSPORT` regex had (removed - see git
  history) - matching ordinary alphanumeric codes throughout a document.
- **Passport numbers as a standalone field** (as opposed to the MRZ
  block) - same reasoning: no public checksum for most countries.
- **~150+ countries without a national ID rule** - the 39 above cover
  every country where Faker (or independent research, for the health/
  passport rules) provided a way to verify a real checksum. Most of
  Africa, the Middle East beyond Israel, Southeast Asia beyond
  Taiwan/Thailand's contact-card testing, and Central/South America
  beyond Brazil/Mexico/Chile/Colombia-adjacent research are not covered.

## Known, real bugs found and fixed during this work

Documented in detail in code comments and `README.md`'s Known
Limitations, summarized here since they show what "verified" actually
caught:

1. **`ADDRESS` regex false positive** - "close" (the common English word,
   e.g. "at the close of the meeting") matched as the street-suffix
   "Close", with a wide enough context window to swallow a real nearby
   email/phone. Found via the multilingual corpus, fixed by requiring
   Title Case/ALL CAPS instead of case-insensitive matching.
2. **IBAN, UK NINO, French INSEE, Swedish personnummer** all initially
   missed their conventional spaced/grouped display format (e.g. `GB29
   NWBK 6016 1331 9268 19`), matching only the compact unbroken-digit
   form - found one at a time via real documents and a systematic re-check
   after the first instance was found.
3. **Tech-jargon over-redaction** - a real technical resume had 25 false
   PERSON + 17 false ORGANIZATION matches from framework/tool names
   (Docker, jQuery, Node.js, ...) looking like proper nouns to the NER
   model. Fixed with a curated exclusion list.
4. **North Macedonia vs. Bosnia checksum** - both former-Yugoslav JMBG
   numbers share the same weights and were wrongly assumed identical;
   they diverge at one edge case (weighted sum mod 11 == 1), which
   silently rejected ~1/11 of otherwise-valid North Macedonian numbers.
5. **Dead code** - a `_US_PASSPORT` regex existed but was never wired
   into detection; removed rather than silently activated, since its
   shape was too collision-prone to ship.
6. **`EIRCODE` regex used bare `\s`** instead of a literal space, so it
   matched across newlines - found by running the tool on a real CV where
   the employer name "G4S" (a real security company) was immediately
   followed by a line break and then a year ("G4S\n2019"), which false-
   matched as an Irish postal code and hid a real company name under a
   misleading label. Fixed by requiring a literal space.
7. **`ADDRESS` regex was fully case-sensitive** - found via a real bank
   statement whose extracted PDF text rendered the account holder's
   address in lowercase ("47 quins cottages", " road"), which sailed
   through completely unredacted (twice - once in the address block,
   once inside a payment reference string). Fixed by splitting suffix
   words into an unambiguous group (Road, Cottages, Terrace, ...) matched
   case-insensitively, and an ambiguous group (Close, Court, Park, Row,
   Way, Place - all common English words) that stays Title-Case/ALL-CAPS
   only, preserving the original false-positive fix for those.
8. **Masked card numbers weren't detected at all** - found via the same
   real bank statement, which displays cards as `416598******4764`
   rather than a contiguous digit run. `CREDIT_CARD`'s Luhn check never
   even considered it a candidate since the asterisks break up the
   digits. Added a separate pattern for the masked format.
9. **Overlap merge dropped a longer match entirely** - the same real
   statement had a payment reference ("Charley rutledge Elizabeth
   scanlon 47 quins cottages rossbrien road..."). NER found "Charley" as
   a short PERSON match starting a few characters before the much
   longer ADDRESS regex match, which only partially overlapped it (not
   fully contained it). The merge step sorted candidates by start
   position, kept "Charley" first, then dropped the entire ADDRESS
   match as "overlapping an earlier match" - silently leaking the whole
   address and both surnames, none of which showed up as a detection
   gap since detection had actually found it correctly. Fixed by
   sorting by match length first (longest wins) regardless of start
   position, checked against every match already kept rather than just
   the most recent one.
10. **PDF redaction silently failed on some multi-word matches** - even
    with #9 fixed, PyMuPDF's `page.search_for()` occasionally can't find
    a correctly-detected multi-word phrase as one contiguous string on
    the page (internal text-run boundaries), while every individual word
    in it is independently findable. Added a per-word fallback so a
    match that fails the full-phrase search still gets redacted instead
    of silently staying exposed.
11. **BIC / SWIFT codes weren't detected** - the same statement printed
    the bank's BIC (`REVOIE23`) right next to the IBAN, fully exposed.
    Added a `BIC` rule, but deliberately guarded it two ways because the
    raw 8/11-char shape collides badly with ordinary ALL-CAPS words that
    carry a valid ISO country code in the country position ("DATABASE" =
    DATA+BA+SE, "RESEARCH" = RESE+AR+CH): (a) the country code must be a
    real ISO 3166-1 value, and (b) a "BIC"/"SWIFT" label must precede the
    code. The label requirement is what actually makes it safe; the
    trade-off is that an unlabelled BIC in free text isn't caught, which
    is far preferable to over-redacting every "DATABASE"/"RESEARCH".

## How to extend this

- New regex rule: see `CONTRIBUTING.md` § "Adding a detection rule".
- New national ID: see `CONTRIBUTING.md` § "Adding a national ID format" -
  check Faker's provider source for a real checksum before trusting its
  generator, add the check function, and validate with
  `tools/audit_national_ids.py`.
- New language coverage: add cases to `tools/audit_corpus.py` and see
  what breaks.
