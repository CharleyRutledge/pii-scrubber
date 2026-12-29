# Reference

Detail that doesn't fit in the [README](../README.md): what is detected, the
known limitations, and the Windows `doctor` helper.

### Detected entity types

| Label | Source |
|---|---|
| EMAIL, PHONE, SSN, CREDIT_CARD, IP_ADDRESS, MAC_ADDRESS, IBAN, ADDRESS, URL, FILE_PATH, SOCIAL_PROFILE | regex |
| National IDs (39 countries, see table below) | regex, checksum-validated where a real algorithm exists |
| `PASSPORT_MRZ` (any issuing country) | regex, ICAO 9303 checksum-validated |
| Health insurance: `DE_KVNR` (Germany), `UK_NHS_NUMBER`, `CA_ON_HEALTH` (Ontario) | regex, checksum-validated |
| PERSON (also caught via title-prefixed regex, e.g. "MR CHARLEY RUTLEDGE") | regex + spaCy NER |
| LOCATION, ORGANIZATION, AFFILIATION | spaCy NER |

`FILE_PATH` catches `file://` URIs, which often leak a local OS username via
the path. `PASSPORT_MRZ` detects the two-line Machine Readable Zone printed
on every passport worldwide (ICAO 9303 standard) rather than a per-country
passport-number pattern - passport formats vary hugely by country and
mostly have no public checksum of their own, so a bare "letters + digits"
pattern would be far too collision-prone; the MRZ is identical in structure
across every issuing country and carries four real check digits. Verified
against ICAO's own published worked example - see `tests/test_mrz.py`.

**Driver's licences are deliberately not implemented.** Researched the UK
format specifically (the most well-documented one): it deterministically
encodes surname, birth date, and initials into 11 of its 16 characters,
but its own documentation describes the final characters as
"computer-generated"/random - there is no real checksum. US licences vary
by state with no federal standard and, as far as could be verified, no
checksum either. Implementing a format-only pattern for either would
reintroduce exactly the collision risk that `_US_PASSPORT` (removed
earlier - see git history) had: matching against ordinary alphanumeric
codes throughout a document. If you know of a driver's licence format
with a real public checksum, contributions are welcome.

#### National ID coverage

| Country | Label | Checksum algorithm |
|---|---|---|
| Ireland | `PPS_NUMBER` | letter checksum |
| Ireland (postal code) | `EIRCODE` | format only |
| United Kingdom | `UK_NINO` | format only (letter/prefix constraints) |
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
| Hungary | `HU_SZEMELYI` | weighted mod 11 (direction depends on birth year) |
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
| Switzerland | `CH_AHV` | EAN-13-style checksum, fixed `756` prefix |
| Israel | `IL_TZ` | Luhn-family |
| Croatia | `HR_OIB` | ISO 7064 MOD 11,10 |
| Latvia | `LV_PERSONAS_KODS` | weighted mod 11 |
| North Macedonia | `MK_EMBG` | weighted mod 11 |
| Belgium | `BE_RRN` | mod 97 |
| Bosnia and Herzegovina | `BA_JMB` | weighted mod 11 (see note below) |
| Ukraine | `UA_RNOKPP` | weighted mod 11 mod 10 |
| Taiwan | `TW_ID` | letter-weighted positional sum |
| India | `IN_AADHAAR` | Verhoeff |
| Chile | `CL_RUT` | mod 11, cycling weights |
| Czech Republic / Slovakia | `CZ_SK_RODNE_CISLO` | divisible by 11 |

North Macedonia and Bosnia's formats both descend from the shared
former-Yugoslav JMBG numbering system and use the same weights, but their
reference algorithms differ in one edge case (weighted sum mod 11 == 1):
North Macedonia maps it to check digit 0, Bosnia treats it as genuinely
unallocatable. They're implemented as two separate checked functions, not
one shared one - an earlier version of this code wrongly assumed they were
identical, which silently rejected about 1 in 11 otherwise-valid North
Macedonian numbers (see `tests/test_national_ids.py` for the vector that
catches a regression).

All 39 were validated against hundreds of locale-appropriate synthetic
documents generated with [Faker](https://faker.readthedocs.io/) - see
`tools/audit_national_ids.py`. Where Faker itself can't generate a real
checksum-valid example for a country (it has gaps too - see the script's
output for specifics), the rule is instead verified with a hand-computed
test vector in `tests/test_national_ids.py`. More countries are welcome -
see [CONTRIBUTING.md](https://github.com/CharleyRutledge/pii-scrubber/blob/main/CONTRIBUTING.md).

Several of these are also commonly displayed with punctuation/spacing
rather than as a bare digit run, confirmed against authoritative sources
and handled explicitly: French INSEE (`1 85 03 75 116 001 27`), Swedish
personnummer's full-century form (`19960804-5820`), Dutch BSN
(`1234.56.789`), Spanish NIF/NIE (`12345678-Z`), and Australian TFN
(`123 456 782`) - in addition to IBAN and UK NINO, mentioned above. Not
every remaining rule has been checked for a real alternate display format
this thoroughly yet (e.g. Norwegian, Hungarian) - if you know of one,
please open an issue or PR.

## Known limitations

- **NER is English-only and unreliable on other languages.** The bundled
  spaCy model (`en_core_web_sm`) was trained on English. On non-English
  text it will miss most names/places, and can misclassify ordinary words
  as PERSON/ORGANIZATION (e.g. Spanish "gobierno"/"trimestre" flagged as
  ORGANIZATION in testing). Regex rules (email, phone, credit card, etc.)
  are largely language-agnostic and still work. For non-English documents,
  treat NER output as noisy and either spot-check carefully or use
  `use_ner=False` and rely on regex rules alone. Emails were reliably
  redacted across every language tested (English, Spanish, French, German,
  Chinese, Arabic, Japanese); name/location detection was not.
- **Rare NER false positives on placeholder/non-name text** (e.g. spaCy
  occasionally tags "Lorem ipsum" boilerplate as PERSON). Harmless in
  practice, but a reminder that NER output isn't ground truth.
- **Generic NER on real documents misses things.** spaCy's small English
  model can fail to recognize a name with no surrounding sentence context
  (e.g. a signer's name alone on a line in a letter footer), even when it
  gets the same name right in a full sentence. A structural heuristic
  catches some of these (a short all-caps line next to a detected address
  is treated as a place name), but this isn't exhaustive.
- **Dense technical content (resumes/CVs, skills lists) can be
  over-redacted.** Found by testing against a real technical resume: a
  bulleted list of tool/framework names (Docker, jQuery, Neo4j, etc.) is
  full of capitalized, proper-noun-shaped tokens that a generic NER model
  frequently misreads as PERSON or ORGANIZATION - one real resume had 25
  false PERSON matches before mitigation. A curated exclusion list
  (`nonpii_terms.py`) fixes the common cases, but it's a fixed list, not
  a general solution - an unlisted framework/tool name can still get
  swept up. Contributions adding more terms are welcome.
- **Country/format-specific identifiers you haven't added a rule for won't
  be caught.** The regex rules were built out against real US/Irish
  documents during development; a national ID format or postal code from
  elsewhere may need its own rule. International phone numbers are matched
  when written with a `+` or `00` country code; a national-format number
  without one is only caught in the 3-3-4 grouping (`085 555 0142` is,
  `020 7946 0958` is not) - see
  [CONTRIBUTING.md](https://github.com/CharleyRutledge/pii-scrubber/blob/main/CONTRIBUTING.md).
- **Images rely on OCR.** Text in screenshots, scans and photos is read with
  OCR (on by default) and only the words containing PII are boxed out. Blurry,
  tiny, handwritten or heavily stylised text can be missed, and PII cut off at an
  image's edge (half an email address) can't be matched. With `--no-ocr` /
  `ocr=False`, PII baked into an image is invisible to the tool.
- **An image that can't be read is not left visible.** In a PDF it is covered completely, and in a Word or HTML
  file it is left out. Both are reported as a warning.
- **Barcodes and QR codes are not read**, and sideways text in an otherwise upright scan may be missed.
- **Name detection in short image text is weak.** A name alone in a short
  caption may be missed even when emails and phone numbers beside it are caught.
- **A PDF's embedded font can occasionally have a broken glyph mapping**,
  causing text extraction to silently drop or mangle a character. The
  tool detects this (`�` replacement characters) and - with OCR on, the
  default - falls back to rasterizing and OCR'ing that page
  instead of trusting the broken text layer.

## `pii-scrubber doctor`

Diagnoses whether the spaCy NER model (used for `PERSON`/`LOCATION`/
`ORGANIZATION`/`AFFILIATION` detection) can actually load in this
environment. On Windows, spaCy's compiled extension modules are
unsigned, and some machines block unsigned native code from loading via
**Smart App Control** (Settings → Privacy & security → Windows Security
→ App & browser control) or an org-managed **WDAC** policy - surfacing
as `ImportError: DLL load failed ... An Application Control policy has
blocked this file`. This isn't a pii-scrubber bug; regex-based rules
(email, phone, national IDs, etc.) are unaffected and keep working via
`--no-ner`.

When `doctor` detects this specific block, it offers to jump straight
to the relevant Windows UI instead of making you hunt for it:

- **Smart App Control settings** - shows whether it's Off / Evaluation
  (can be turned off right there) / On (Microsoft only supports turning
  it off via a full Windows reinstall).
- **Event Viewer's CodeIntegrity log** - shows the exact policy and file
  hash that got blocked, useful for a targeted WDAC exception or an IT
  request.

Nothing is opened without an explicit "y" at the prompt.
