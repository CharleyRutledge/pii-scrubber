import pytest

from pii_scrubber.core import _merge_overlaps, scrub
from pii_scrubber.entities import EntityMatch


def test_scrub_regex_only_no_ner():
    result = scrub("Email jane.doe@example.com or call 555-123-4567.", use_ner=False)
    assert "[EMAIL]" in result.text
    assert "[PHONE]" in result.text
    assert "jane.doe@example.com" not in result.text
    assert result.counts["EMAIL"] == 1
    assert result.counts["PHONE"] == 1


def test_scrub_preserves_non_pii_text():
    result = scrub("The weather is nice today.", use_ner=False)
    assert result.text == "The weather is nice today."
    assert result.entities == []


def test_overlapping_matches_merge_without_duplication():
    result = scrub("Number: 123-45-6789", use_ner=False)
    assert result.text.count("[SSN]") == 1


def test_longer_regex_match_wins_over_earlier_starting_shorter_ner_match():
    text = (
        "Reference: Charley rutledge Elizabeth scanlon 47 quins cottages "
        "rossbrien road 1024 euro rent"
    )
    result = scrub(text, use_ner=True)
    assert "[ADDRESS]" in result.text
    assert "rutledge" not in result.text.lower()
    assert "cottages" not in result.text.lower()


def test_partially_overlapping_matches_are_redacted_as_one_span():
    text = "to 14 Harbour Street +353 85 555 0142 ok"
    address = EntityMatch("ADDRESS", text[3:25], 3, 25, "regex")
    phone = EntityMatch("PHONE", text[21:37], 21, 37, "regex")
    for matches in ([address, phone], [phone, address]):
        assert _merge_overlaps(text, matches) == [
            EntityMatch("ADDRESS", text[3:37], 3, 37, "regex")
        ]


def test_touching_matches_stay_separate():
    text = "abcdef"
    matches = [EntityMatch("A", "abc", 0, 3, "regex"), EntityMatch("B", "def", 3, 6, "regex")]
    assert _merge_overlaps(text, matches) == matches


@pytest.mark.parametrize("label", ["LOCATION", "PERSON"])
def test_a_place_repeated_alone_in_other_letters_is_removed(monkeypatch, label):
    from pii_scrubber.entities import EntityMatch

    def fake_ner(text, **kwargs):
        start = text.index("Limerick")
        return [EntityMatch(label, "Limerick", start, start + 8, source="ner")]

    monkeypatch.setattr("pii_scrubber.core.find_ner_matches", fake_ner)
    result = scrub("Presenter\nlimerick\nCounty Limerick\nthe limerick was funny\n")
    assert result.text == f"Presenter\n[LOCATION]\nCounty [{label}]\nthe limerick was funny\n"
