"""Regex-based detectors for structured PII (emails, phones, IDs, etc.).

Each rule is a (label, compiled_pattern) pair. Patterns are deliberately
conservative about false positives where possible (e.g. credit cards use a
Luhn check) since scrubbed output is meant to stay readable.
"""

import re
from collections.abc import Iterator

from .entities import EntityMatch
from .mrz import find_passport_matches
from .national_ids import find_national_id_matches


def _luhn_ok(digits: str) -> bool:
    total = 0
    parity = len(digits) % 2
    for i, ch in enumerate(digits):
        d = int(ch)
        if i % 2 == parity:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


_EMAIL = re.compile(r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")

_PHONE = re.compile(
    r"(?<!\d)(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}(?:[ ]?(?:x|ext\.?)[ ]?\d{1,6})?(?!\d)"
)
_LOOSE_PHONES = [
    re.compile(r"(?<![\w+])\+\d{1,3}[ -]\d{8,12}(?!\d)"),
    re.compile(
        r"(?<![\w+])00?1[ .-]{1,3}\d{3}[ .-]{1,3}\d{3}[ .-]{1,3}\d{4}(?:[ ]?(?:x|ext\.?)[ ]?\d{1,6})?(?!\d)"
    ),
]
_LABELLED_PHONE = re.compile(
    r"\b(?:tel(?:ephone)?|phone|mobile|cell|fax)\b\.?(?:[ ](?:number|no\.?))?[ ]?[:=][ ]?"
    r"(?P<value>\(?\d(?:[ ().-]{0,2}\d){6,14})(?!\d)",
    re.IGNORECASE,
)

_COUNTRY_CODE_2 = r"(?:2[07]|3[0-469]|4[013-9]|5[1-8]|6[0-6]|8[1246]|9[0-58])"
_COUNTRY_CODE_3 = (
    r"(?:2(?:1[1-8]|[2-6]\d|9[01789])|3[578]\d|42\d|5[09]\d|6[789]\d|"
    r"8(?:0[08]|5\d|7[08]|8\d)|9(?:6\d|7[0-79]|9[0-68]))"
)
_PHONE_SEP = r"[ \u00a0.\-\u2010\u2011\u2013()/]{0,3}"


def _international_phone_pattern(sep: str) -> re.Pattern[str]:
    """A + or 00, a country code and subscriber digits, with `sep` allowed between digits."""

    def number(min_total: int) -> str:
        return (
            rf"(?:1{sep}[2-9](?:{sep}\d){{9}}"
            rf"|7(?:{sep}\d){{10}}"
            rf"|{_COUNTRY_CODE_2}(?:{sep}0)?(?:{sep}\d){{{min_total - 2},12}}"
            rf"|{_COUNTRY_CODE_3}(?:{sep}0)?(?:{sep}\d){{{min_total - 3},10}})(?!\d)"
        )

    return re.compile(
        r"(?:\((?=(?:\+|00)\d{1,3}\)))?"
        rf"(?:(?<![\d+])\+{number(9)}"
        r"|(?<![\w+])(?<!\d[.,:/-])(?!(?<=\d{4}[ -])\d{4}[ -]\d{4}[ -]\d{4}(?!\d))"
        rf"00{sep}{number(10)})"
    )


_INTERNATIONAL_PHONE = _international_phone_pattern(_PHONE_SEP)
_WRAPPED_INTERNATIONAL_PHONE = _international_phone_pattern(r"[ \u00a0.\-\u2010\u2011\u2013()/\n]{0,3}")
_PHONE_NEXT_LINE = re.compile(r"[ \-]?\n[ \t]?\d{2,4}(?![\w/:]|[.,-]\d)")


def _find_international_phones(text: str) -> Iterator[tuple[int, int]]:
    """Spans of international numbers, including ones wrapped onto a second line.

    A number that is complete on its own line is left at that, so the next
    row of a table is not swallowed. One short enough to be cut off (10
    digits or fewer) also takes a lone group of digits opening the next line.
    """
    whole = []
    for m in _INTERNATIONAL_PHONE.finditer(text):
        end = m.end()
        if sum(c.isdigit() for c in m.group()) <= 10 and (rest := _PHONE_NEXT_LINE.match(text, end)):
            end = rest.end()
        whole.append((m.start(), end))
    yield from whole
    starts = {start for start, _ in whole}
    for m in _WRAPPED_INTERNATIONAL_PHONE.finditer(text):
        if m.start() not in starts and m.group().count("\n") == 1:
            yield m.span()


_SSN = re.compile(r"(?<!\d)\d{3}-\d{2}-\d{4}(?!\d)")

_LABELLED_SSN = re.compile(
    r"\b(?:SSN|social security(?: (?:number|no\.?))?)[ ]?[:=#][ ]?(?P<value>\d{3}[ -]?\d{2}[ -]?\d{4})(?!\d)", re.IGNORECASE
)

_CREDIT_CARD = re.compile(r"(?<!\d)(?:\d[ -]?){12,19}(?!\d)")

_MASKED_CARD = re.compile(r"(?<!\w)\d{4,6}\*{2,12}\d{4}(?!\w)")

_IPV4 = re.compile(
    r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b"
)

_IPV6 = re.compile(r"\b(?:[A-Fa-f0-9]{1,4}:){2,7}[A-Fa-f0-9]{0,4}\b")


_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]{4}){2,7}(?:[ ]?[A-Z0-9]{1,3})?\b")

_ISO_3166_ALPHA2 = frozenset(
    ["AD", "AE", "AF", "AG", "AI", "AL", "AM", "AO", "AQ", "AR", "AS", "AT", "AU", "AW", "AX", "AZ", "BA", "BB", "BD", "BE", "BF", "BG", "BH", "BI", "BJ", "BL", "BM", "BN", "BO", "BQ", "BR", "BS", "BT", "BV", "BW", "BY", "BZ", "CA", "CC", "CD", "CF", "CG", "CH", "CI", "CK", "CL", "CM", "CN", "CO", "CR", "CU", "CV", "CW", "CX", "CY", "CZ", "DE", "DJ", "DK", "DM", "DO", "DZ", "EC", "EE", "EG", "EH", "ER", "ES", "ET", "FI", "FJ", "FK", "FM", "FO", "FR", "GA", "GB", "GD", "GE", "GF", "GG", "GH", "GI", "GL", "GM", "GN", "GP", "GQ", "GR", "GS", "GT", "GU", "GW", "GY", "HK", "HM", "HN", "HR", "HT", "HU", "ID", "IE", "IL", "IM", "IN", "IO", "IQ", "IR", "IS", "IT", "JE", "JM", "JO", "JP", "KE", "KG", "KH", "KI", "KM", "KN", "KP", "KR", "KW", "KY", "KZ", "LA", "LB", "LC", "LI", "LK", "LR", "LS", "LT", "LU", "LV", "LY", "MA", "MC", "MD", "ME", "MF", "MG", "MH", "MK", "ML", "MM", "MN", "MO", "MP", "MQ", "MR", "MS", "MT", "MU", "MV", "MW", "MX", "MY", "MZ", "NA", "NC", "NE", "NF", "NG", "NI", "NL", "NO", "NP", "NR", "NU", "NZ", "OM", "PA", "PE", "PF", "PG", "PH", "PK", "PL", "PM", "PN", "PR", "PS", "PT", "PW", "PY", "QA", "RE", "RO", "RS", "RU", "RW", "SA", "SB", "SC", "SD", "SE", "SG", "SH", "SI", "SJ", "SK", "SL", "SM", "SN", "SO", "SR", "SS", "ST", "SV", "SX", "SY", "SZ", "TC", "TD", "TF", "TG", "TH", "TJ", "TK", "TL", "TM", "TN", "TO", "TR", "TT", "TV", "TW", "TZ", "UA", "UG", "UM", "US", "UY", "UZ", "VA", "VC", "VE", "VG", "VI", "VN", "VU", "WF", "WS", "YE", "YT", "ZA", "ZM", "ZW"]
)

_BIC = re.compile(r"\b[A-Z]{4}([A-Z]{2})[A-Z0-9]{2}(?:[A-Z0-9]{3})?\b")
_BIC_LABEL = re.compile(
    r"(?:BIC|SWIFT)(?:[/\s-]*(?:BIC|SWIFT))?(?:[/\s-]*code)?[^A-Za-z0-9]{0,4}$",
    re.IGNORECASE,
)
_BANK_LABEL = re.compile(r"\b(?:BIC|SWIFT|IBAN)\b", re.IGNORECASE)

_CARD_DETAILS = re.compile(
    r"(?:[ ,]*\n?[ ]*(?:exp(?:iry|ires|iration)?(?:[ .]{1,2}date)?[ .:]*)?(?:0[1-9]|1[0-2])[ ]?/[ ]?(?:20)?\d{2}(?!\d))?"
    r"(?:[ ,]*\n?[ ]*(?:CVC2?|CVV2?|CID|CSC|security code)[ .:]*\d{3,4}(?!\d))?",
    re.IGNORECASE,
)
_CARD_CODE = re.compile(r"\b(?:CVC2?|CVV2?)[ .:]{1,3}(?P<value>\d{3,4})(?!\d)", re.IGNORECASE)

_LABELLED_ID = re.compile(
    r"\b(?:ID|(?i:roll|pin|student|employee|staff|customer|client|member|membership|account|policy|patient|claim"
    r"|(?:submission[ ])?reference)[ ](?i:ID|number|no\.?))[ ]?[:#][ ]?\**"
    r"(?P<value>(?=[\w:/-]*\d)[A-Za-z0-9][\w:/-]{3,}[A-Za-z0-9])"
)

_MAC_ADDRESS = re.compile(r"\b(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}\b")

_PPS_NUMBER = re.compile(r"(?<!\d)\d{7}[A-Za-z](?:[AaWw])?")

_EIRCODE = re.compile(r"\b[A-Za-z]\d[0-9A-Za-z] [0-9A-Za-z]{4}\b")
_EIRCODE_ROUTING_KEYS = (
    "A41 A42 A45 A63 A67 A75 A81 A82 A83 A84 A85 A86 A91 A92 A94 A96 A98 C15 D01 D02 D03 D04 D05 D06 D07 "
    "D08 D09 D10 D11 D12 D13 D14 D15 D16 D17 D18 D20 D22 D24 D6W E21 E25 E32 E34 E41 E45 E53 E91 F12 F23 "
    "F26 F28 F31 F35 F42 F45 F52 F56 F91 F92 F93 F94 H12 H14 H16 H18 H23 H53 H54 H62 H65 H71 H91 K32 K34 "
    "K36 K45 K56 K67 K78 N37 N39 N41 N91 P12 P14 P17 P24 P25 P31 P32 P36 P43 P47 P51 P56 P61 P67 P72 P75 "
    "P81 P85 R14 R21 R32 R35 R42 R45 R51 R56 R93 R95 T12 T23 T34 T45 T56 V14 V15 V23 V31 V35 V42 V92 V93 "
    "V94 V95 W12 W23 W34 W91 X35 X42 X91 Y14 Y21 Y25 Y34 Y35"
).replace(" ", "|")
_EIRCODE_NO_SPACE = re.compile(
    rf"\b(?:{_EIRCODE_ROUTING_KEYS})[0-9AC-FHKNPRTV-Y]{{4}}\b", re.IGNORECASE
)

_ADDRESS_SUFFIXES_ANY_CASE = [
    "Road", "Rd\\.?", "Street", "St\\.?", "Avenue", "Ave\\.?", "Lane", "Ln\\.?",
    "Drive", "Dr\\.?", "Cottages", "Terrace", "Square", "Sq\\.?", "Grove",
    "Crescent", "Walk", "Boulevard", "Blvd\\.?",
]
_ADDRESS_SUFFIXES_TITLE_CASE_ONLY = [
    "Way", "WAY", "Close", "CLOSE", "Court", "COURT", "Ct\\.?", "CT\\.?",
    "Place", "PLACE", "Pl\\.?", "PL\\.?", "Park", "PARK", "Row", "ROW",
]
_ADDRESS_SUFFIX = (
    rf"(?:(?i:{'|'.join(_ADDRESS_SUFFIXES_ANY_CASE)})"
    rf"|{'|'.join(_ADDRESS_SUFFIXES_TITLE_CASE_ONLY)})(?!\w)"
)
_PROSE_WORDS = [
    "address", "an", "and", "are", "as", "at", "be", "been", "but", "by", "call",
    "can", "contact", "did", "do", "does", "email", "for", "from", "had", "has",
    "have", "he", "her", "his", "if", "in", "into", "is", "it", "its", "live",
    "lived", "lives", "living", "located", "me", "mobile", "moved", "my", "near",
    "not", "on", "or", "our", "phone", "please", "resides", "she", "so", "tel",
    "telephone", "than", "that", "their", "then", "there", "they", "this", "to",
    "until", "updated", "via", "was", "we", "were", "when", "where", "which",
    "while", "who", "will", "with", "you", "your",
]
_PROSE_WORD = (
    rf"(?:(?:{'|'.join(f'[{w[0].upper()}{w[0]}]{w[1:]}' for w in _PROSE_WORDS)}|a)\b"
    r"|(?<!\d )the\b|The\b(?=\s+[a-z])|I\b(?=\s+[a-z])|(?:of|upon)\b(?!\s+[A-Z]))"
)
_ADDRESS_WORD = (
    rf"(?!{_PROSE_WORD})(?!\d{{3}}-\d{{2,3}}-\d{{4}}|\d{{7}})"
    r"(?:[A-Za-z]{1,3}\.|#?[\w'\u2019/&-]{1,30}(?![\w:]|[\w.+-]{0,64}@))"
)
_ADDRESS_SEP = r"[ \t\u00a0,()]{1,8}"
_ADDRESS_LINE = re.compile(
    rf"(?<!\w)(?<!\d-)(?:(?:{_ADDRESS_WORD}{_ADDRESS_SEP}){{1,6}}{_ADDRESS_SUFFIX}"
    rf"|(?=[A-Z]){_ADDRESS_SUFFIX}(?={_ADDRESS_SEP}[A-Z0-9]))"
    rf"(?:{_ADDRESS_SEP}{_ADDRESS_WORD}){{0,6}}"
)

_CALENDAR = (
    "Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday|January|February|March|April|May|June|July|August"
    "|September|October|November|December"
)
_FIRM_WORD = rf"(?!(?:{_CALENDAR}|The|And|Dear)\b)[A-Z][A-Za-z'\u2019-]{{1,30}}"
_FIRMS = [
    re.compile(rf"\b{_FIRM_WORD}(?:,[ ]{_FIRM_WORD}){{1,3}}[ ]and[ ]{_FIRM_WORD}\b"),
    re.compile(
        rf"\b{_FIRM_WORD}(?:[ ]{_FIRM_WORD}){{0,3}}[ ](?:and[ ]Sons|Ltd|Limited|LLC|LLP|Inc|PLC|GmbH|DAC)(?![\w-])"
    ),
]
_SALUTATION = re.compile(
    r"\bDear[ ](?!(?:Sir|Madam|Valued|Customer|Client|Member|Team|All|Colleagues?|Friends?|Hiring)\b)"
    r"(?P<value>(?:(?:Mr|Mrs|Ms|Miss|Dr)\.?[ ])?[A-Z][a-z'\u2019-]{1,30}(?:[ ][A-Z][a-z'\u2019-]{1,30}){0,2})"
    r"(?=[ ]*[,:\n])"
)

_US_STATE = (
    "A[KLRSZ]|C[AOT]|D[CE]|F[LM]|G[AU]|HI|I[ADLN]|K[SY]|LA|M[ADEHINOPST]|N[CDEHJMVY]|O[HKR]|P[ARW]|RI|S[CD]"
    "|T[NX]|UT|V[AIT]|W[AIVY]"
)
_US_ADDRESSES = [
    re.compile(
        r"(?:(?<![\w-])\d{1,6}[A-Za-z]?(?:[ ]+(?:[A-Z#][\w.'#-]{0,30}|\d{1,5}[a-z]{0,2})){1,8}[ ]*(?:,[ ]*\n?|\n)[ ]*)?"
        rf"\b[A-Z][\w.'-]{{1,30}}(?:[ ][A-Z][\w.'-]{{1,30}}){{0,3}},[ ]+(?:{_US_STATE})[ ]+\d{{5}}(?:-\d{{4}})?(?!\d)"
    ),
    re.compile(
        r"\b(?:PSC|CMR|Unit|USNV|USNS|USS|USCGC)[ ][^\n]{1,40}(?:,[ ]*\n?|\n|[ ])[ ]*"
        r"(?:APO|FPO|DPO),?[ ]+A[AEP][ ]+\d{5}(?:-\d{4})?(?!\d)"
    ),
]

_TITLED_NAME = re.compile(
    r"\b(?:[Mm][Rr]|[Mm][Rr][Ss]|[Mm][Ss]|[Mm][Ii][Ss][Ss]|[Mm][Xx]|[Dd][Rr]|[Pp][Rr][Oo][Ff])\.?"
    r"\s+[A-Z][A-Za-z'-]*(?:\s+[A-Z][A-Za-z'-]*){1,3}\b"
)

_FILE_URI = re.compile(r"\bfile:/{1,3}[^\s<>\"')\]]+", re.IGNORECASE)

_SCHEME_URL = re.compile(r"\b(?:https?|ftp)://[^\s<>\"')\]]+", re.IGNORECASE)

_PROFILE_URL = re.compile(
    r"\b(?:www\.)?(?:linkedin\.com/in|linkedin\.com/company|github\.com|"
    r"gitlab\.com|twitter\.com|x\.com|behance\.net|dribbble\.com)/[A-Za-z0-9\-_/%.]+",
    re.IGNORECASE,
)


_WHOLE_PART = re.compile(r"(?<![\d.])\d{1,15}\.$")


def _find_credit_cards(text: str) -> Iterator[tuple[int, int]]:
    """Card numbers, with the expiry date and security code that follow them.

    The digits of an expiry date after the number can look like part of it,
    so groups are dropped from the end until the check digit is right. Many
    other numbers have 12 digits, so those also need a date or code after them.
    """
    for m in _CREDIT_CARD.finditer(text):
        number = m.group().rstrip(" -")
        while len(digits := re.sub(r"[ -]", "", number)) >= 12:
            end = m.start() + len(number)
            details = _CARD_DETAILS.match(text, end).end()
            if _luhn_ok(digits) and (len(digits) > 12 or details > end):
                yield m.start(), details
                break
            shorter = re.match(r"(.*\d)[ -]+\d+$", number)
            if not shorter:
                break
            number = shorter.group(1)


_AMOUNT = r"[-+]?[ ]?(?:[€£$][ ]?\d[\d,. ]*|\d[\d,. ]*[ ]?(?:[€£$]|EUR|GBP|USD))"
_PAYEE_AFTER_AMOUNT = re.compile(
    rf"^(?P<name>[^\n]+)\n(?:{_AMOUNT}[ ]*\n){{1,3}}(?:Reference:[^\n]*\n)?(?:To|From):[ ]*(?P<payee>[^\n]*)",
    re.MULTILINE,
)
_PAYEE_BEFORE_CARD = re.compile(r"^(?:To|From):[ ]*(?P<payee>[^\n]+)\n[ ]*Card:", re.MULTILINE)
_TRANSFER_WORDS = re.compile(r"(?:(?:Transfer|Payment|Refund|Top-up)[ ]+(?:to|from|by)|To|From)\b:?[ ]*", re.IGNORECASE)


def _find_payees(text: str) -> Iterator[tuple[int, int]]:
    """Who was paid, and where, on a bank statement: the description above
    the amounts and the whole "To:" or "From:" line under them. Shops and
    shortened place names there mean nothing to name detection.
    """
    for pattern in (_PAYEE_AFTER_AMOUNT, _PAYEE_BEFORE_CARD):
        for m in pattern.finditer(text):
            for part, value in m.groupdict().items():
                start, end = m.span(part)
                if part == "name" and (words := _TRANSFER_WORDS.match(value)):
                    start += words.end()
                if text[start:end].strip():
                    yield start, start + len(text[start:end].rstrip())


def _find_bics(text: str) -> Iterator[re.Match]:
    """Codes right after a BIC or SWIFT label, or near any bank label.

    Tables often list the labels first and the values after them. There, a
    code must have a digit in it or match the bank in a nearby IBAN, so that
    capitalised words such as CUSTOMER are left alone.
    """
    for m in _BIC.finditer(text):
        if m.group(1) not in _ISO_3166_ALPHA2:
            continue
        preceding = text[max(0, m.start() - 24):m.start()]
        if _BIC_LABEL.search(preceding):
            yield m
            continue
        nearby = text[max(0, m.start() - 200):m.end() + 200]
        same_bank = any(i.group().replace(" ", "")[4:8] == m.group()[:4] for i in _IBAN.finditer(nearby))
        if same_bank or (_BANK_LABEL.search(nearby) and any(c.isdigit() for c in m.group())):
            yield m


_SIMPLE_RULES = [
    ("EMAIL", _EMAIL),
    ("PHONE", _PHONE),
    *(("PHONE", pattern) for pattern in _LOOSE_PHONES),
    ("CREDIT_CARD", _MASKED_CARD),
    ("SSN", _SSN),
    ("PPS_NUMBER", _PPS_NUMBER),
    ("IP_ADDRESS", _IPV4),
    ("IP_ADDRESS", _IPV6),
    ("MAC_ADDRESS", _MAC_ADDRESS),
    ("IBAN", _IBAN),
    ("EIRCODE", _EIRCODE),
    ("EIRCODE", _EIRCODE_NO_SPACE),
    ("ADDRESS", _ADDRESS_LINE),
    *(("ADDRESS", pattern) for pattern in _US_ADDRESSES),
    *(("ORGANIZATION", pattern) for pattern in _FIRMS),
    ("PERSON", _TITLED_NAME),
    ("FILE_PATH", _FILE_URI),
    ("URL", _SCHEME_URL),
    ("SOCIAL_PROFILE", _PROFILE_URL),
]


_LABELLED_RULES = [
    ("PHONE", _LABELLED_PHONE),
    ("CREDIT_CARD", _CARD_CODE),
    ("ID_NUMBER", _LABELLED_ID),
    ("PERSON", _SALUTATION),
    ("SSN", _LABELLED_SSN),
]


def find_regex_matches(text: str) -> list[EntityMatch]:
    matches: list[EntityMatch] = []

    for label, pattern in _SIMPLE_RULES:
        for m in pattern.finditer(text):
            matches.append(
                EntityMatch(label, m.group(), m.start(), m.end(), source="regex")
            )

    for start, end in _find_credit_cards(text):
        matches.append(EntityMatch("CREDIT_CARD", text[start:end], start, end, source="regex"))

    for label, pattern in _LABELLED_RULES:
        for m in pattern.finditer(text):
            matches.append(EntityMatch(label, m.group("value"), *m.span("value"), source="regex"))

    for start, end in _find_payees(text):
        matches.append(EntityMatch("PAYEE", text[start:end], start, end, source="regex"))

    for m in _find_bics(text):
        matches.append(
            EntityMatch("BIC", m.group(), m.start(), m.end(), source="regex")
        )

    matches.extend(find_national_id_matches(text))
    matches.extend(find_passport_matches(text))

    for start, end in _find_international_phones(text):
        matches.append(EntityMatch("PHONE", text[start:end], start, end, source="regex"))

    return [m for m in matches if not _is_fraction(text, m.start, m.end)]


def _is_fraction(text: str, start: int, end: int) -> bool:
    """Whether the span is only the digits after a decimal point, as in
    849.5524480187556. Those are part of an amount, not a number of their own.
    """
    return bool(_WHOLE_PART.search(text, max(0, start - 16), start)) and text[start:end].isdigit()
