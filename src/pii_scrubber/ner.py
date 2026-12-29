"""spaCy-based NER detection for free-text PII (names, locations, orgs)."""

import re
from functools import lru_cache

from .entities import EntityMatch
from .nonpii_terms import is_known_nonpii_term

_ALLCAPS_WORD = re.compile(r"\b[A-ZÀ-ÖØ-Þ]{2,}\b")


def _normalize_for_ner(text: str) -> str:
    return _ALLCAPS_WORD.sub(lambda m: m.group().capitalize(), text)


_NER_LABEL_MAP = {
    "PERSON": "PERSON",
    "GPE": "LOCATION",
    "LOC": "LOCATION",
    "ORG": "ORGANIZATION",
    "FAC": "LOCATION",
    "NORP": "AFFILIATION",
}

_DEFAULT_MODEL = "en_core_web_sm"


@lru_cache(maxsize=4)
def _load_model(model_name: str):
    import spacy

    try:
        return spacy.load(model_name)
    except OSError as exc:
        raise RuntimeError(
            f"spaCy model '{model_name}' is not installed. Run:\n"
            f"    python -m spacy download {model_name}"
        ) from exc


def find_ner_matches(
    text: str, model_name: str = _DEFAULT_MODEL, labels: set[str] | None = None
) -> list[EntityMatch]:
    """Run spaCy NER over text and return PII entity matches.

    `labels` restricts output to a subset of our label names (e.g. {"PERSON"});
    defaults to every label in `_NER_LABEL_MAP`.
    """
    return find_ner_matches_many([text], model_name, labels)[0]


def find_ner_matches_many(
    texts: list[str], model_name: str = _DEFAULT_MODEL, labels: set[str] | None = None
) -> list[list[EntityMatch]]:
    """`find_ner_matches` for many texts, in batches. Texts without a letter,
    such as amounts, can't hold a name and are skipped."""
    found: list[list[EntityMatch]] = [[] for _ in texts]
    wordy = [i for i, t in enumerate(texts) if any(c.isalpha() for c in t)]
    if wordy:
        nlp = _load_model(model_name)
        docs = nlp.pipe((_normalize_for_ner(texts[i]) for i in wordy), batch_size=128)
        for i, doc in zip(wordy, docs):
            found[i] = _matches(texts[i], doc, labels)
    return found


def _matches(text: str, doc, labels: set[str] | None) -> list[EntityMatch]:
    matches: list[EntityMatch] = []
    for ent in doc.ents:
        our_label = _NER_LABEL_MAP.get(ent.label_)
        if our_label is None:
            continue
        if labels is not None and our_label not in labels:
            continue
        original_span = text[ent.start_char:ent.end_char]
        if is_known_nonpii_term(original_span):
            continue
        matches.append(
            EntityMatch(our_label, original_span, ent.start_char, ent.end_char, source="ner")
        )

    return matches
