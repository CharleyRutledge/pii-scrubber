"""One file's scrubbing settings, with a memory of what was already checked.

Spreadsheets and documents repeat the same short texts many times, and name
detection is slow when called once per cell, so texts are checked in batches
and each different one only once.
"""

import re

from .core import ScrubResult, redact_text, scrub, scrub_many
from .entities import EntityMatch
from .rules import find_regex_matches


class Scrubber:
    def __init__(self, stats: dict | None = None, **options):
        self._stats = stats
        self._options = options
        self._known: dict[str, ScrubResult] = {}

    def prepare(self, texts) -> None:
        """Check many texts at once, so later calls are answered from memory."""
        new = list(dict.fromkeys(t for t in texts if t.strip() and t not in self._known))
        self._known.update(zip(new, scrub_many(new, **self._options)))

    def entities(self, text: str) -> list[EntityMatch]:
        if text not in self._known:
            self._known[text] = scrub(text, **self._options)
        found = self._known[text].entities
        self.count(e.label for e in found)
        return found

    def text(self, text: str) -> str:
        return redact_text(text, self.entities(text)) if text.strip() else text

    def rules(self, text: str) -> str:
        """Only the fixed patterns, for text that isn't written language."""
        found = scrub(text, use_ner=False).entities
        self.count(e.label for e in found)
        return redact_text(text, found)

    def value(self, label: str, text: str) -> str:
        """Scrub a value using its field name too. "0871234567" alone could
        be anything, but under "phone" it is a phone number."""
        done = self.text(text)
        if done != text or not text.strip():
            return done
        words = re.sub(r"(?<=[a-z])(?=[A-Z])|[_\-]+", " ", label).strip()
        prefix = f"{words}: "
        for m in find_regex_matches(prefix + text):
            if m.start >= len(prefix) and m.end - m.start == len(text.strip()):
                self.count([m.label])
                return f"[{m.label}]"
        return text

    def count(self, labels) -> None:
        if self._stats is not None:
            for label in labels:
                self._stats[label] = self._stats.get(label, 0) + 1
