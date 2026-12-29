"""Core scrub API: merges regex + NER matches and redacts text in place."""

import re
from bisect import bisect_right
from dataclasses import dataclass, field
from pathlib import Path

from .entities import EntityMatch
from .ner import find_ner_matches, find_ner_matches_many
from .rules import find_regex_matches


@dataclass
class ScrubResult:
    text: str
    entities: list[EntityMatch] = field(default_factory=list)

    @property
    def counts(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for e in self.entities:
            out[e.label] = out.get(e.label, 0) + 1
        return out


def _merge_overlaps(text: str, matches: list[EntityMatch]) -> list[EntityMatch]:
    """Merge each group of overlapping matches into one span covering all of
    them, labelled after the longest match (regex rules win over NER on an
    exact tie, then the earliest start, then rule order).

    Every character of every match ends up redacted. Keeping only the winner
    leaked whatever part of a losing match stuck out past it: an ADDRESS match
    ending inside a phone number left the rest of the number readable, and a
    short NER PERSON match overlapping the start of a long ADDRESS match could
    drop one or the other.
    """

    def rank(m: EntityMatch) -> tuple[int, bool, int]:
        return (-(m.end - m.start), m.source != "regex", m.start)

    merged: list[EntityMatch] = []
    group: list[EntityMatch] = []
    group_end = 0

    def flush() -> None:
        if group:
            best = min(group, key=rank)
            start = group[0].start
            merged.append(
                EntityMatch(best.label, text[start:group_end], start, group_end, best.source)
            )

    for m in sorted(matches, key=lambda m: m.start):
        if group and m.start < group_end:
            group.append(m)
            group_end = max(group_end, m.end)
        else:
            flush()
            group = [m]
            group_end = m.end
    flush()
    return merged


_ADDRESS_ADJACENT_LABELS = {"ADDRESS", "EIRCODE"}


def _find_adjacent_location_lines(text: str, matches: list[EntityMatch]) -> list[EntityMatch]:
    """A bare place name on its own line inside a postal address block (e.g.
    "LIMERICK" on the line between a street and an Eircode) often has too
    little sentence context for generic NER to recognize as a location.
    Structurally, a short all-caps line directly touching an already-found
    ADDRESS/EIRCODE line is very likely the city/town - catch it here.
    """
    lines = text.splitlines(keepends=True)
    line_starts = []
    cursor = 0
    for line in lines:
        line_starts.append(cursor)
        cursor += len(line)

    def line_index_for(offset: int) -> int:
        return max(0, bisect_right(line_starts, offset) - 1)

    covered = [(m.start, m.end) for m in matches]

    def is_covered(start: int, end: int) -> bool:
        return any(s < end and e > start for s, e in covered)

    found: list[EntityMatch] = []
    anchor_line_idxs = {
        line_index_for(m.start) for m in matches if m.label in _ADDRESS_ADJACENT_LABELS
    }

    for anchor_idx in anchor_line_idxs:
        for candidate_idx in (anchor_idx - 1, anchor_idx + 1):
            if candidate_idx < 0 or candidate_idx >= len(lines):
                continue
            raw_line = lines[candidate_idx]
            stripped = raw_line.strip()
            word_count = len(stripped.split())
            if not (0 < len(stripped) <= 30 and 1 <= word_count <= 3):
                continue
            if not stripped.isupper() or not any(c.isalpha() for c in stripped):
                continue

            start = line_starts[candidate_idx] + raw_line.index(stripped)
            end = start + len(stripped)
            if is_covered(start, end):
                continue

            found.append(EntityMatch("LOCATION", stripped, start, end, source="heuristic"))
            covered.append((start, end))

    return found


def _find_repeated_place_lines(text: str, matches: list[EntityMatch]) -> list[EntityMatch]:
    """A line that is only a place found elsewhere, written differently, such
    as "limerick" in an address block above "Co Limerick". Name detection
    often takes a town for a person, so both labels count.
    """
    places = {
        line.strip().casefold()
        for m in matches if m.label in ("LOCATION", "PERSON")
        for line in m.text.splitlines() if len(line.strip()) >= 4
    }
    if not places:
        return []
    return [
        EntityMatch("LOCATION", m.group(1), *m.span(1), source="heuristic")
        for m in re.finditer(r"^[ \t]*(\S[^\n]*?)[ \t]*$", text, re.MULTILINE)
        if m.group(1).casefold() in places
    ]


def redact_text(text: str, matches: list[EntityMatch]) -> str:
    out = []
    cursor = 0
    for m in matches:
        out.append(text[cursor:m.start])
        out.append(f"[{m.label}]")
        cursor = m.end
    out.append(text[cursor:])
    return "".join(out)


_CHUNK_CHARS = 60_000


def _chunk_ranges(text: str) -> list[tuple[int, int]]:
    ranges, start, n = [], 0, len(text)
    while start < n:
        end = min(start + _CHUNK_CHARS, n)
        if end < n:
            nl = text.rfind("\n", start, end)
            if nl > start:
                end = nl + 1
        ranges.append((start, end))
        start = end
    return ranges


def scrub(
    text: str,
    use_ner: bool = True,
    ner_model: str = "en_core_web_sm",
    ner_labels: set[str] | None = None,
) -> ScrubResult:
    """Scrub PII from a text string, returning redacted text and found entities."""
    if len(text) > _CHUNK_CHARS * 1.5:
        parts, entities = [], []
        for start, end in _chunk_ranges(text):
            r = _scrub_chunk(text[start:end], use_ner, ner_model, ner_labels)
            parts.append(r.text)
            entities += [
                EntityMatch(e.label, e.text, e.start + start, e.end + start, e.source)
                for e in r.entities
            ]
        return ScrubResult(text="".join(parts), entities=entities)
    return _scrub_chunk(text, use_ner, ner_model, ner_labels)


def _scrub_chunk(
    text: str,
    use_ner: bool,
    ner_model: str,
    ner_labels: set[str] | None,
) -> ScrubResult:
    matches = find_regex_matches(text)
    if use_ner:
        matches += find_ner_matches(text, model_name=ner_model, labels=ner_labels)
    return _finish(text, matches)


def _finish(text: str, matches: list[EntityMatch]) -> ScrubResult:
    matches = matches + _find_adjacent_location_lines(text, matches)
    matches += _find_repeated_place_lines(text, matches)

    merged = _merge_overlaps(text, matches)
    return ScrubResult(text=redact_text(text, merged), entities=merged)


def scrub_many(
    texts: list[str],
    use_ner: bool = True,
    ner_model: str = "en_core_web_sm",
    ner_labels: set[str] | None = None,
) -> list[ScrubResult]:
    """`scrub` for many short texts, several times faster than one by one."""
    results: list[ScrubResult | None] = [None] * len(texts)
    short = [i for i, t in enumerate(texts) if len(t) <= _CHUNK_CHARS]
    named: list[list[EntityMatch]] = [[] for _ in short]
    if use_ner:
        named = find_ner_matches_many([texts[i] for i in short], model_name=ner_model, labels=ner_labels)
    for i, names in zip(short, named):
        results[i] = _finish(texts[i], find_regex_matches(texts[i]) + names)
    return [
        r if r is not None else scrub(t, use_ner=use_ner, ner_model=ner_model, ner_labels=ner_labels)
        for t, r in zip(texts, results)
    ]


def scrub_file(
    path: str | Path,
    use_ner: bool = True,
    ner_model: str = "en_core_web_sm",
    ner_labels: set[str] | None = None,
) -> ScrubResult:
    """Extract text from a file (.txt/.md/.pdf/.docx/.csv/.json) and scrub it."""
    from .extractors import extract_text

    text = extract_text(path)
    return scrub(text, use_ner=use_ner, ner_model=ner_model, ner_labels=ner_labels)
