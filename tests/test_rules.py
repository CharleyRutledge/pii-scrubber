import pytest

from pii_scrubber.core import scrub
from pii_scrubber.rules import find_regex_matches


def test_email_detected():
    matches = find_regex_matches("Contact me at jane.doe@example.com please.")
    labels = [m.label for m in matches]
    assert "EMAIL" in labels


def test_phone_detected():
    matches = find_regex_matches("Call 555-123-4567 tomorrow.")
    assert any(m.label == "PHONE" for m in matches)


def test_ssn_detected():
    matches = find_regex_matches("SSN: 123-45-6789")
    assert any(m.label == "SSN" for m in matches)


def test_credit_card_luhn_filters_invalid():
    valid = find_regex_matches("Card: 4111 1111 1111 1111")
    assert any(m.label == "CREDIT_CARD" for m in valid)

    invalid = find_regex_matches("Ref number: 1234 5678 9012 3459")
    assert not any(m.label == "CREDIT_CARD" for m in invalid)


def test_ip_address_detected():
    matches = find_regex_matches("Server at 192.168.1.10 is down.")
    assert any(m.label == "IP_ADDRESS" for m in matches)


def test_eircode_requires_literal_space_not_any_whitespace():
    matches = find_regex_matches("G4S\n2019")
    assert not any(m.label == "EIRCODE" for m in matches)


def test_eircode_still_matches_real_examples():
    matches = find_regex_matches("Address: V94 275E")
    assert any(m.label == "EIRCODE" and m.text == "V94 275E" for m in matches)


def test_address_suffix_words_dont_match_as_common_lowercase_english():
    text = (
        "Contact jane.doe@example.com or 555-123-4567 after the close of "
        "the meeting; let's park the discussion and pick a way forward."
    )
    matches = find_regex_matches(text)

    assert not any(m.label == "ADDRESS" for m in matches)
    assert any(m.label == "EMAIL" and m.text == "jane.doe@example.com" for m in matches)
    assert any(m.label == "PHONE" for m in matches)


def test_address_suffix_still_matches_title_case_real_address():
    matches = find_regex_matches("47 Quins Cottages, Rossbrien Road")
    assert any(m.label == "ADDRESS" for m in matches)


def test_address_suffix_matches_lowercase_real_bank_statement_text():
    matches = find_regex_matches("47 quins cottages")
    assert any(m.label == "ADDRESS" for m in matches)

    matches = find_regex_matches("rossbrien road")
    assert any(m.label == "ADDRESS" for m in matches)


def test_address_suffix_ambiguous_words_still_require_capitalization():
    text = (
        "Contact jane.doe@example.com or 555-123-4567 after the close of "
        "the meeting; let's park the discussion and pick a way forward."
    )
    matches = find_regex_matches(text)
    assert not any(m.label == "ADDRESS" for m in matches)


def test_masked_card_number_detected():
    matches = find_regex_matches("Card: 416598******4764")
    assert any(
        m.label == "CREDIT_CARD" and m.text == "416598******4764" for m in matches
    )


def test_iban_detected_with_conventional_spacing():
    spaced = find_regex_matches("IBAN: GB29 NWBK 6016 1331 9268 19")
    assert any(m.label == "IBAN" and m.text == "GB29 NWBK 6016 1331 9268 19" for m in spaced)

    compact = find_regex_matches("IBAN: DE89370400440532013000")
    assert any(m.label == "IBAN" and m.text == "DE89370400440532013000" for m in compact)


def test_bic_detected_when_labelled():
    for text, code in [
        ("BIC: REVOIE23", "REVOIE23"),
        ("SWIFT: BOFAUS3NXXX", "BOFAUS3NXXX"),
        ("SWIFT code BARCGB22", "BARCGB22"),
        ("BIC/SWIFT: CHASUS33", "CHASUS33"),
    ]:
        matches = find_regex_matches(text)
        assert any(m.label == "BIC" and m.text == code for m in matches), text


def test_bic_not_flagged_on_common_all_caps_words():
    text = "Our DATABASE is down while RESEARCH into DELIVERY continues."
    matches = find_regex_matches(text)
    assert not any(m.label == "BIC" for m in matches)


def test_bic_requires_a_label_not_just_the_shape():
    matches = find_regex_matches("The reference REVOIE23 was noted.")
    assert not any(m.label == "BIC" for m in matches)


def test_bic_invalid_country_code_rejected():
    matches = find_regex_matches("BIC: REVOZZ23")
    assert not any(m.label == "BIC" for m in matches)


@pytest.mark.parametrize(
    "number",
    [
        "+353 85 555 0142",
        "+44 20 7946 0958",
        "+353 1 555 0142",
        "+353855550142",
        "+353-85-555-0142",
        "+353 85\u00a0555\u00a00142",
        "+44 (0)20 7946 0958",
        "(+353) 85 555 0142",
        "+1 (555) 123-4567",
        "+49 30 901820",
        "00353 85 555 0142",
        "0044 20 7946 0958",
    ],
)
def test_international_phone_fully_redacted(number):
    result = scrub(f"Call {number}, thanks.", use_ner=False)
    assert result.text == "Call [PHONE], thanks."


def test_consecutive_international_phones_are_separate_matches():
    result = scrub("00353 85 555 0142 00353 85 555 0143", use_ner=False)
    assert result.text == "[PHONE] [PHONE]"


@pytest.mark.parametrize(
    "text",
    [
        "Ref 353855550142",
        "Ref 00123456789",
        "Ref +1234567890123456789",
        "Ref +999 85 555 0142",
        "Growth of +20 000 000 units",
        "At 2024-01-01T10:00:00+00:00",
        "Ref 1234 0044 3456 7890",
        "CPF 001.234.567-89",
    ],
)
def test_international_phone_ignores_other_digit_runs(text):
    assert not any(m.label == "PHONE" for m in find_regex_matches(text))


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("IBAN GB29 NWBK 6016 1331 9268 19", "IBAN [IBAN]"),
        ("Card 4111 1111 1111 1111", "Card [CREDIT_CARD]"),
        ("SSN 123-45-6789", "SSN [SSN]"),
    ],
)
def test_international_phone_does_not_relabel_other_identifiers(text, expected):
    assert scrub(text, use_ner=False).text == expected


def test_address_in_prose_leaves_surrounding_words_and_phone_intact():
    result = scrub(
        "We have updated your address to 14 Harbour Street, Galway and your "
        "contact number to +353 85 555 0142.",
        use_ner=False,
    )
    assert result.text == (
        "We have updated your address to [ADDRESS] and your contact number to [PHONE]."
    )


@pytest.mark.parametrize(
    "address",
    [
        "12 The Avenue",
        "The Square, Galway",
        "Flat 2, 14 Harbour (Lower) Street, Co. Clare, D04 X285",
        "100 Main St., Portland, OR 97201-1234",
        "47 quins cottages rossbrien road limerick",
    ],
)
def test_whole_address_is_matched(address):
    assert scrub(f"Address: {address}", use_ner=False).text == "Address: [ADDRESS]"


@pytest.mark.parametrize("text", ["The road was quiet.", "It is on the street now."])
def test_street_word_without_a_name_is_not_an_address(text):
    assert not any(m.label == "ADDRESS" for m in find_regex_matches(text))


def test_address_stops_before_labelled_fields_and_emails():
    result = scrub(
        "14 Harbour Street, Galway, jane.doe@example.com Phone: 555-123-4567",
        use_ner=False,
    )
    assert result.text == "[ADDRESS], [EMAIL] Phone: [PHONE]"


@pytest.mark.parametrize(
    "number",
    [
        "+353\n85 555 0142",
        "+353 85\n555 0142",
        "+353 85 555\n0142",
        "+44 7700 900\n123",
        "+33 1 99 00 12\n34",
        "+1 (555) 123-\n4567",
        "0044 20 7946\n0958",
    ],
)
def test_international_phone_wrapped_onto_the_next_line(number):
    assert scrub(f"Call {number} today.", use_ner=False).text == "Call [PHONE] today."


@pytest.mark.parametrize("next_line", ["25", "2026-01-02", "12 items", "1,200.00", "085"])
def test_complete_international_phone_leaves_the_next_line_alone(next_line):
    result = scrub(f"+353 85 555 0142\n{next_line}", use_ner=False)
    assert result.text == f"[PHONE]\n{next_line}"


@pytest.mark.parametrize("code", ["D02X576", "d02x576", "D6WXY00", "T12 AB34"])
def test_eircode_with_and_without_a_space(code):
    assert scrub(f"Cork, {code}.", use_ner=False).text == "Cork, [EIRCODE]."


@pytest.mark.parametrize("text", ["D99X576", "Model B12X576", "D02X5761"])
def test_codes_that_are_not_eircodes_are_kept(text):
    assert scrub(text, use_ner=False).text == text


@pytest.mark.parametrize(
    "text, code",
    [
        ("IBAN\nBIC\nIE64IRCE92050112345678\nIRCEIE2D\n", "IRCEIE2D"),
        ("IBAN  BIC\nDE89370400440532013000  COBADEFF370", "COBADEFF370"),
        ("GB29 NWBK 6016 1331 9268 19\nNWBKGBXX", "NWBKGBXX"),
    ],
)
def test_bic_in_a_table_away_from_its_label(text, code):
    assert any(m.label == "BIC" and m.text == code for m in find_regex_matches(text))


def test_words_near_a_bank_label_are_not_bics():
    text = "CUSTOMER BALANCES\nIBAN\nBIC\nIE64IRCE92050112345678\nIRCEIE2D\nDELIVERY"
    assert [m.text for m in find_regex_matches(text) if m.label == "BIC"] == ["IRCEIE2D"]


def test_shops_and_places_on_a_bank_statement():
    text = (
        "Dec 8, 2026\nNorthbank\n€48.02\nTo: Northbank S.a, Mill On Sh\nCard: 1234\n"
        "Dec 9, 2026\nTransfer from LAURA BENNETT\n€40.00\n€928.11\nReference: Rent\nFrom: LAURA BENNETT\n"
        "Dec 9, 2026\nInterest\n€0.10\n€928.21\nDec 10, 2026\n"
    )
    assert scrub(text, use_ner=False).text == (
        "Dec 8, 2026\n[PAYEE]\n€48.02\nTo: [PAYEE]\nCard: 1234\n"
        "Dec 9, 2026\nTransfer from [PAYEE]\n€40.00\n€928.11\nReference: Rent\nFrom: [PAYEE]\n"
        "Dec 9, 2026\nInterest\n€0.10\n€928.21\nDec 10, 2026\n"
    )


def test_to_and_from_outside_a_statement_are_not_payees():
    text = "From: the team\nTo: everyone\nSubject: Lunch\n\nIt costs €12.00 each.\nTo: do"
    assert scrub(text, use_ner=False).text == text


@pytest.mark.parametrize(
    "text, left",
    [
        ("Card 4111 1111 1111 1111 05/34", "Card [CREDIT_CARD]"),
        ("Card 4222222222222 05/34 today", "Card [CREDIT_CARD] today"),
        ("378282246310005 11/28\nCID: 6946\n", "[CREDIT_CARD]\n"),
        ("4111111111111111, exp. date 05/2034, CVV: 123.", "[CREDIT_CARD]."),
        ("CVC: 598", "CVC: [CREDIT_CARD]"),
        ("501800000009 05/34", "[CREDIT_CARD]"),
        ("home (22372 Gentry Rapids Apt. 108\nMorganfurt, NE 46127), call", "home ([ADDRESS]), call"),
        ("Send to 65604 Jacob Road, West Robertbury, WV 70414-1234.", "Send to [ADDRESS]."),
        ("at PSC 6990, Box 7976\nAPO AA 47336.", "at [ADDRESS]."),
        ("number (+01 8922891704),", "number ([PHONE]),"),
        ("Tel: 4138581484", "Tel: [PHONE]"),
        ("001 - 275 - 525 - 1562x4213", "[PHONE]"),
        ("Submission Reference Number: AB1234567", "Submission Reference Number: [ID_NUMBER]"),
        ("Interviewer ID: 3XCIXOC4 | Team: 2", "Interviewer ID: [ID_NUMBER] | Team: 2"),
    ],
)
def test_card_details_us_addresses_phones_and_labelled_ids(text, left):
    assert scrub(text, use_ner=False).text == left


@pytest.mark.parametrize(
    "text",
    [
        "The ID: unknown",
        "Chapter 12 Reading, PA today",
        "Version 4 Alpha, OK 5 items",
        "phone: see page 12",
        "In 2023 Sales, IN 2024 Sales",
        "4111 1111 1111 1112 05/34",
        "Part 501800000009 in stock",
    ],
)
def test_text_that_only_resembles_those_is_left_alone(text):
    assert scrub(text, use_ner=False).text == text


def test_digits_after_a_decimal_point_are_not_numbers_of_their_own():
    text = "Vacation,849.4111111111111111\nRent,12.44051104359\n"
    assert scrub(text, use_ner=False).text == text
    assert scrub("Card no.4111111111111111", use_ner=False).text == "Card no.[CREDIT_CARD]"


@pytest.mark.parametrize(
    "text, left",
    [
        ("the team at Hayden, Calderon and Howell should", "the team at [ORGANIZATION] should"),
        ("from Jones and Sons today", "from [ORGANIZATION] today"),
        ("paid Valdez Ltd.", "paid [ORGANIZATION]."),
        ("Dear Christopher Love,\nyour plan", "Dear [PERSON],\nyour plan"),
        ("Dear Mrs. Mitchell:", "Dear [PERSON]:"),
    ],
)
def test_firm_names_and_salutations(text, left):
    assert scrub(text, use_ner=False).text == left


@pytest.mark.parametrize(
    "text",
    [
        "Open Monday, Tuesday and Friday",
        "Dear Sir,",
        "Dear Valued Customer,",
        "apples, pears and plums",
        "The fee is limited.",
    ],
)
def test_text_that_only_resembles_a_firm_or_salutation_is_left_alone(text):
    assert scrub(text, use_ner=False).text == text
