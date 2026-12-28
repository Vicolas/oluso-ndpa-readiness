"""Remove common personal identifiers from free text before it reaches an LLM.

Brief Section 4.2: before any free text is sent to a provider, a lightweight
pass removes email addresses, phone numbers, 11-digit NIN/BVN-like numbers and
card-like numbers, and the user is told what was removed. This is a safety net
for a demo that asks for fictional data, not a guarantee: names and addresses
are not detected, which is why the demo still says "fictional data only".

Order matters. Phone numbers are matched before card-like numbers, because
``+234 803 123 4567`` has 13 digits and would otherwise look like a card.
Placeholders keep the sentence readable for the model ("call [PHONE REMOVED]").
"""

from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict

_RULES: list[tuple[str, re.Pattern[str], str]] = [
    ("email address", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[EMAIL REMOVED]"),
    (
        "phone number",
        # Nigerian mobile numbers: +234 / 234 / 0, then 70x-91x, then 7 more digits,
        # with optional spaces or dashes between digit groups.
        re.compile(r"(?<![\d+])(?:\+?234[\s-]?|0)[789][01]\d(?:[\s-]?\d){7}(?!\d)"),
        "[PHONE REMOVED]",
    ),
    (
        "card-like number",
        re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)"),
        "[CARD NUMBER REMOVED]",
    ),
    ("NIN/BVN-like number", re.compile(r"(?<!\d)\d{11}(?!\d)"), "[ID NUMBER REMOVED]"),
]


class Redaction(BaseModel):
    """The cleaned text and how many of each identifier were removed."""

    model_config = ConfigDict(frozen=True)

    text: str
    removed: dict[str, int]

    @property
    def changed(self) -> bool:
        return bool(self.removed)

    def summary(self) -> str:
        """A sentence for the UI, e.g. "Removed 1 email address and 2 phone numbers"."""
        if not self.removed:
            return "Nothing was removed."
        parts = [f"{n} {kind if n == 1 else _plural(kind)}" for kind, n in self.removed.items()]
        listed = parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} and {parts[-1]}"
        return f"Removed {listed} before sending your text to the AI provider."


def _plural(kind: str) -> str:
    return f"{kind}es" if kind.endswith("s") else f"{kind}s"


def redact(text: str) -> Redaction:
    removed: dict[str, int] = {}
    for kind, pattern, placeholder in _RULES:
        text, count = pattern.subn(placeholder, text)
        if count:
            removed[kind] = count
    return Redaction(text=text, removed=removed)
