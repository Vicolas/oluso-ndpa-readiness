"""Resolve a reference to the exact words it points at.

A unit's text keeps a line break before every sub-provision (see
``corpus/structure.py``), so resolving ``Art. 10(14)`` means: find the line
that starts with ``(14)`` and take it, plus following lines, up to the next
provision at the same or a higher level.

Marker styles found in the corpus:

* ``(14)`` numbered sub-sections and sub-articles
* ``(c)`` or ``c)`` lettered paragraphs
* ``iv.`` roman-numbered list items (the Schedule 7 sector and tier lists)

What counts as "the end" of a provision depends on its level:

* a number ``(n)`` ends at the next numbered marker;
* a letter ``(c)`` ends at the next letter ``(d)`` or at any numbered marker;
* a roman item ``iv.`` ends at the next roman item, any letter or any number.

Letters are matched by *succession* (``c`` ends at ``d``) rather than "any
letter", because lettered lists can contain markers such as ``(i)`` that look
roman: in GAID Art. 8(3) the items run a) to i).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from oluso.core.citations.refs import LegalRef
from oluso.core.models import CorpusUnit

_MARKER = re.compile(
    r"^(?:\((?P<paren>[0-9a-z]{1,5})\)|(?P<half>[a-z]{1,4})\)|(?P<roman>[ivxl]{1,6})\.)\s"
)


@dataclass(frozen=True)
class Marker:
    value: str
    kind: str  # "number", "letter" or "roman"


def marker_of(line: str) -> Marker | None:
    """Return the sub-provision marker a line starts with, if any."""
    match = _MARKER.match(line)
    if not match:
        return None
    if match.group("roman"):
        return Marker(match.group("roman"), "roman")
    value = match.group("paren") or match.group("half")
    return Marker(value, "number" if value.isdigit() else "letter")


def _next_letter(value: str) -> str:
    return chr(ord(value[-1]) + 1) if len(value) == 1 else ""


def _ends(current: Marker, line: str) -> bool:
    """Does ``line`` start the provision after ``current`` (same or higher level)?"""
    other = marker_of(line)
    if other is None:
        return False
    if current.kind == "number":
        return other.kind == "number"
    if current.kind == "letter":
        return other.kind == "number" or (
            other.kind == "letter" and other.value == _next_letter(current.value)
        )
    return True  # roman item: any marker that follows ends it


def _find(lines: list[str], value: str) -> tuple[int, int] | None:
    """Locate the provision ``value`` within ``lines``: (start, end) line indexes."""
    for start, line in enumerate(lines):
        marker = marker_of(line)
        if marker is None or marker.value != value:
            continue
        end = start + 1
        while end < len(lines) and not _ends(marker, lines[end]):
            end += 1
        return start, end
    return None


@dataclass(frozen=True)
class Resolved:
    """The words a reference points at, and the PDF pages they start and end on."""

    text: str
    page: int
    page_end: int


def _resolve_span(unit: CorpusUnit, path: tuple[str, ...]) -> tuple[int, int] | None:
    """(start, end) line indexes in ``unit.text`` that ``path`` points at."""
    lines = unit.text.split("\n")
    start, end = 0, len(lines)
    for value in path:
        found = _find(lines[start:end], value)
        if found is None:
            return None
        start, end = start + found[0], start + found[1]
    return start, end


def resolve_lines(unit: CorpusUnit, path: tuple[str, ...]) -> list[str] | None:
    """The lines of ``unit`` that ``path`` points at, or None if any step is missing."""
    span = _resolve_span(unit, path)
    return unit.text.split("\n")[span[0] : span[1]] if span else None


def resolve(unit: CorpusUnit, path: tuple[str, ...]) -> Resolved | None:
    span = _resolve_span(unit, path)
    if span is None:
        return None
    lines = unit.text.split("\n")
    return Resolved(
        "\n".join(lines[span[0] : span[1]]),
        page=unit.line_pages[span[0]],
        page_end=unit.line_pages[span[1] - 1],
    )


def resolve_text(unit: CorpusUnit, path: tuple[str, ...]) -> str | None:
    lines = resolve_lines(unit, path)
    return "\n".join(lines) if lines is not None else None


def _children(lines: list[str], start: int, end: int, own_line: bool) -> list[tuple[str, int, int]]:
    """Direct sub-provisions inside lines[start:end]: (value, start, end) for each.

    The first marker after the provision's own line sets the child level; only markers of
    that kind count, so "(b)" inside "(1)" is not a child of the section itself.
    """
    first = start + 1 if own_line else start
    kind = next((m.kind for line in lines[first:end] if (m := marker_of(line))), None)
    out: list[tuple[str, int, int]] = []
    for i in range(first, end):
        marker = marker_of(lines[i])
        if marker is None or marker.kind != kind:
            continue
        stop = i + 1
        while stop < end and not _ends(marker, lines[stop]):
            stop += 1
        out.append((marker.value, i, stop))
    return out


def full_paths(unit: CorpusUnit, path: tuple[str, ...]) -> list[tuple[str, ...]]:
    """Every complete path in ``unit`` that ``path`` could mean, level by level.

    A path that exists exactly is returned alone. Otherwise one level may have been left
    out, as models write "s.34(b)" for s.34(1)(b): each way of filling that level in is
    returned, so the caller can tell one match from several.
    """
    lines = unit.text.split("\n")
    exact: list[tuple[str, ...]] = []
    filled: list[tuple[str, ...]] = []

    def walk(span: tuple[int, int], done: tuple[str, ...], rest: tuple[str, ...], skipped: bool):
        if not rest:
            (filled if skipped else exact).append(done)
            return
        for value, s, e in _children(lines, span[0], span[1], own_line=bool(done)):
            if value == rest[0]:
                walk((s, e), (*done, value), rest[1:], skipped)
            if not skipped:
                walk((s, e), (*done, value), rest, True)

    walk((0, len(lines)), (), path, False)
    return exact or list(dict.fromkeys(filled))


def child_markers(unit: CorpusUnit, path: tuple[str, ...], kind: str) -> list[str]:
    """Markers of the given kind directly listed inside ``path``, in order.

    Used to count list items, e.g. the 13 sectors in GAID Sch. 7 para. 1(1)(c)
    or the six UHL factors in GAID Sch. 7 para. 2(2).
    """
    lines = resolve_lines(unit, path)
    if lines is None:
        return []
    # Skip the first line: it is the provision's own marker.
    found = []
    for line in lines[1:] if path else lines:
        marker = marker_of(line)
        if marker is not None and marker.kind == kind:
            found.append(marker.value)
    return found


class CorpusIndex:
    """Look up units by canonical reference. Pure: built from already-loaded units."""

    def __init__(self, units: list[CorpusUnit]) -> None:
        self._units = {(u.instrument, u.section_or_article): u for u in units}

    def unit(self, ref: LegalRef) -> CorpusUnit | None:
        return self._units.get((ref.instrument, ref.unit))

    def resolve(self, ref: LegalRef) -> Resolved | None:
        """The exact text ``ref`` points at and its page, or None if not in the corpus."""
        unit = self.unit(ref)
        return resolve(unit, ref.path) if unit is not None else None

    def text(self, ref: LegalRef) -> str | None:
        found = self.resolve(ref)
        return found.text if found else None

    def __contains__(self, ref: LegalRef) -> bool:
        return self.resolve(ref) is not None
