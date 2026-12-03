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


_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")

_PHONE = re.compile(
    r"(?<!\d)(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}(?!\d)"
)

_SSN = re.compile(r"(?<!\d)\d{3}-\d{2}-\d{4}(?!\d)")

_CREDIT_CARD = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")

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

_MAC_ADDRESS = re.compile(r"\b(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}\b")

_PPS_NUMBER = re.compile(r"(?<!\d)\d{7}[A-Za-z](?:[AaWw])?")

_EIRCODE = re.compile(r"\b[A-Za-z]\d[0-9A-Za-z] [0-9A-Za-z]{4}\b")

_ADDRESS_SUFFIXES_ANY_CASE = [
    "Road", "Rd", "Street", "St", "Avenue", "Ave", "Lane", "Ln", "Drive", "Dr",
    "Cottages", "Terrace", "Square", "Sq", "Grove", "Crescent", "Walk",
    "Boulevard", "Blvd",
]
_ADDRESS_SUFFIXES_TITLE_CASE_ONLY = [
    "Way", "Close", "Court", "Ct", "Place", "Pl", "Park", "Row",
]
_ANY_CASE_PATTERN = "|".join(f"{w}\\.?" for w in _ADDRESS_SUFFIXES_ANY_CASE)
_TITLE_CASE_PATTERN = "|".join(
    f"{w}\\.?|{w.upper()}\\.?" for w in _ADDRESS_SUFFIXES_TITLE_CASE_ONLY
)
_ADDRESS_SUFFIX_PATTERN = rf"(?i:{_ANY_CASE_PATTERN})|(?:{_TITLE_CASE_PATTERN})"
_ADDRESS_LINE = re.compile(
    rf"[^\n]{{0,40}}\b(?:{_ADDRESS_SUFFIX_PATTERN})\b[^\n]{{0,40}}"
)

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


def _find_credit_cards(text: str) -> Iterator[re.Match]:
    for m in _CREDIT_CARD.finditer(text):
        digits = re.sub(r"[ -]", "", m.group())
        if 13 <= len(digits) <= 19 and _luhn_ok(digits):
            yield m


def _find_bics(text: str) -> Iterator[re.Match]:
    for m in _BIC.finditer(text):
        if m.group(1) not in _ISO_3166_ALPHA2:
            continue
        preceding = text[max(0, m.start() - 24):m.start()]
        if _BIC_LABEL.search(preceding):
            yield m


_SIMPLE_RULES = [
    ("EMAIL", _EMAIL),
    ("PHONE", _PHONE),
    ("CREDIT_CARD", _MASKED_CARD),
    ("SSN", _SSN),
    ("PPS_NUMBER", _PPS_NUMBER),
    ("IP_ADDRESS", _IPV4),
    ("IP_ADDRESS", _IPV6),
    ("MAC_ADDRESS", _MAC_ADDRESS),
    ("IBAN", _IBAN),
    ("EIRCODE", _EIRCODE),
    ("ADDRESS", _ADDRESS_LINE),
    ("PERSON", _TITLED_NAME),
    ("FILE_PATH", _FILE_URI),
    ("URL", _SCHEME_URL),
    ("SOCIAL_PROFILE", _PROFILE_URL),
]


def find_regex_matches(text: str) -> list[EntityMatch]:
    matches: list[EntityMatch] = []

    for label, pattern in _SIMPLE_RULES:
        for m in pattern.finditer(text):
            matches.append(
                EntityMatch(label, m.group(), m.start(), m.end(), source="regex")
            )

    for m in _find_credit_cards(text):
        matches.append(
            EntityMatch("CREDIT_CARD", m.group(), m.start(), m.end(), source="regex")
        )

    for m in _find_bics(text):
        matches.append(
            EntityMatch("BIC", m.group(), m.start(), m.end(), source="regex")
        )

    matches.extend(find_national_id_matches(text))
    matches.extend(find_passport_matches(text))

    return matches
