from pii_scrubber.ner import find_ner_matches


def test_allcaps_name_recognized_via_casing_normalization():
    matches = find_ner_matches("MR CHARLEY RUTLEDGE lives near LIMERICK.")
    labels = {m.label for m in matches}
    assert "PERSON" in labels or any("CHARLEY" in m.text for m in matches)


def test_common_tech_terms_not_flagged_as_pii():
    text = (
        "Skills: Docker, Git, JSON, jQuery, Node.js, Jira, HTML5, XML, "
        "GraphQL, TypeScript, MongoDB, Kubernetes."
    )
    matches = find_ner_matches(text)
    flagged_texts = {m.text.strip() for m in matches}

    for term in ["Docker", "Git", "JSON", "jQuery", "Node.js", "Jira", "HTML5"]:
        assert term not in flagged_texts, f"{term!r} should not be flagged as PII"


def test_real_name_still_detected_alongside_tech_terms():
    text = "Contact John Carter regarding the Docker and Kubernetes migration."
    matches = find_ner_matches(text)
    assert any(m.label == "PERSON" and "Carter" in m.text for m in matches)
