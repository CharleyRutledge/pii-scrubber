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
