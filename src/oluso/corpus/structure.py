"""Step 2 of the corpus pipeline: group clean lines into citable units.

A *unit* is the smallest thing a citation names as a whole:

* NDPA: each section ``s.1`` … ``s.66``, plus the Schedule (``Sch.``).
* GAID: the title page (``Title``, which carries the instrument's reference
  number), the authority and preamble (``Preamble``), each article ``Art. 1`` …
  ``Art. 52``, each schedule ``Sch. 1`` … ``Sch. 10``, and the signature block
  (``Closing``). Schedule 7, the registration Guidance Notice that the rule
  engine depends on, is split further into its numbered paragraphs
  (``Sch. 7 para. 1`` …) so that citations such as "Schedule 7, para. 2(4)" resolve.

**The sequence guard.** A new section or article is recognised only if its
number is the *next expected* one. This one rule removes almost every false
match, such as a line that happens to begin "25, 32, and 40" or a schedule
paragraph numbered "2.", without fragile lookahead heuristics. The tests then
check that every expected number was found.

**Line breaks.** Wrapped lines are joined with spaces, but a line that starts
with a sub-provision marker such as ``(14)``, ``(c)``, ``c)`` or ``iv.`` keeps
its line break, and so does the first line on a new page (for page accuracy).
``core/citations/resolve.py`` relies on the sub-provision breaks to find the
exact words of ``Art. 10(14)``.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from oluso.core.models import CorpusUnit, Instrument
from oluso.corpus.pdf_text import Line

# A line that opens a numbered or lettered sub-provision.
SUBPROVISION_START = re.compile(r"^(\(\d{1,3}\)|\([a-z]{1,5}\)|[a-z]{1,4}\)|[ivxl]{1,6}\.)\s")


def has_lowercase(text: str) -> bool:
    return any(c.islower() for c in text)


@dataclass
class _UnitDraft:
    """A unit being assembled line by line."""

    instrument: Instrument
    ref: str
    title: str | None
    part: str | None
    page: int
    lines: list[tuple[str, int]] = field(default_factory=list)  # (text, page)
    page_end: int = 0

    def add(self, line: Line, text: str | None = None) -> None:
        self.lines.append((line.text if text is None else text, line.page))
        self.page_end = max(self.page_end, line.page)

    def build(self, corpus_version: str) -> CorpusUnit:
        text, line_pages = join_lines(self.lines)
        return CorpusUnit(
            unit_id=unit_id(self.instrument, self.ref),
            instrument=self.instrument,
            part=self.part,
            section_or_article=self.ref,
            title=self.title,
            page=self.page,
            page_end=max(self.page, self.page_end),
            text=text,
            line_pages=tuple(line_pages) if text else (),
            corpus_version=corpus_version,
        )


def unit_id(instrument: str, ref: str) -> str:
    """Stable, URL-safe id: ("GAID", "Sch. 7 para. 2") -> "gaid-sch-7-para-2"."""
    slug = re.sub(r"[^a-z0-9]+", "-", ref.lower()).strip("-")
    return f"{instrument.lower()}-{slug}"


_LEADING_NUMBER = re.compile(r"^\((\d{1,3})\)\s")


def _leading_number(text: str) -> int | None:
    match = _LEADING_NUMBER.match(text)
    return int(match.group(1)) if match else None


def _starts_subprovision(text: str, last_number: int) -> bool:
    """Does this wrapped line open a new sub-provision?

    A numbered marker must also be *in sequence*: one more than the last, or (1)
    if the unit has no numbered marker yet. Otherwise it is a number that happens
    to wrap to the start of a line, as in GAID Sch. 7 para. 7(2): "... within
    twelve / (12) calendar months", or NDPA s.48(2): "... under subsection /
    (1) shall include". Numbering never restarts at (1) inside a unit.
    """
    if not SUBPROVISION_START.match(text):
        return False
    number = _leading_number(text)
    if number is None:
        return True
    return number == last_number + 1


def join_lines(lines: Iterable[tuple[str, int]]) -> tuple[str, list[int]]:
    """Join wrapped lines with spaces; keep a line break before each sub-provision.

    Takes (text, page) pairs. Returns the joined text and, for each resulting
    line, the page it starts on.
    """
    out = ""
    pages: list[int] = []
    last_number = 0
    for text, page in lines:
        if not out:
            out = text
            pages.append(page)
            last_number = _leading_number(text) or 0
        elif _starts_subprovision(text, last_number):
            out += "\n" + text
            pages.append(page)
            last_number = _leading_number(text) or last_number
        elif out.endswith("-"):
            # "risk-" + "based" -> "risk-based": the hyphen is part of the word.
            out += text
        elif page != pages[-1]:
            # A page break inside a provision. Breaking the line here keeps page
            # numbers accurate for long schedules that have no sub-provision
            # markers. Unmarked lines never end a provision, so resolution is unaffected.
            out += "\n" + text
            pages.append(page)
        else:
            out += " " + text
    return out, pages


# --------------------------------------------------------------------------- #
# NDPA
# --------------------------------------------------------------------------- #

NDPA_SECTION_COUNT = 66
_NDPA_ARRANGEMENT_ITEM = re.compile(r"^(\d{1,2})\. (.+)$")
_NDPA_SECTION_START = re.compile(r"^(\d{1,2})\.(?:\s*—\s*|\s+)(.*)$")
_PART_HEADING = re.compile(r"^PART\s*([IVXL]+)\s*—\s*(.*)$")


_MINOR_WORDS = {"of", "and", "the", "to", "a", "an", "in", "for", "its", "on"}


def _part_label(roman: str, name: str) -> str:
    """ "PART V — PRINCIPLES AND LAWFUL BASIS" -> "Part V — Principles and Lawful Basis"."""
    words = name.strip().lower().split()
    titled = [
        w if (i > 0 and w.strip(",") in _MINOR_WORDS) else w.capitalize()
        for i, w in enumerate(words)
    ]
    return f"Part {roman} — {' '.join(titled)}"


def _ndpa_arrangement(lines: list[Line]) -> tuple[dict[int, str], dict[int, str]]:
    """Read section titles and parts from the Act's "Arrangement of Sections" table."""
    titles: dict[int, str] = {}
    parts: dict[int, str] = {}
    current_part: tuple[str, str] | None = None
    in_table = False
    for line in lines:
        if line.text == "ARRANGEMENT OF SECTIONS":
            in_table = True
            continue
        if not in_table:
            continue
        if line.text.startswith("ENACTED by") or line.text == "SCHEDULE":
            break
        if heading := _PART_HEADING.match(line.text):
            current_part = (heading.group(1), heading.group(2))
            continue
        if item := _NDPA_ARRANGEMENT_ITEM.match(line.text):
            number = int(item.group(1))
            titles[number] = item.group(2).strip()
            if current_part:
                parts[number] = _part_label(*current_part)
            continue
        if current_part and not has_lowercase(line.text):
            # Wrapped part name, e.g. "AND ITS GOVERNING COUNCIL".
            current_part = (current_part[0], f"{current_part[1]} {line.text}")
    return titles, parts


def parse_ndpa(lines: list[Line], corpus_version: str) -> list[CorpusUnit]:
    """Group NDPA body lines into sections 1-66 and the Schedule."""
    titles, parts = _ndpa_arrangement(lines)
    units: list[_UnitDraft] = []
    current: _UnitDraft | None = None
    expected = 1
    started = False
    skipping_part_heading = False

    for line in lines:
        text = line.text
        if not started:
            started = text.startswith("ENACTED by")
            continue
        if text == "EXPLANATORY MEMORANDUM":
            break  # not part of the enacted text

        # The heading prints as "SCHEDULE Section 8(3)": the cross-reference to
        # s.8(3) sits in the body column on that page.
        if expected > NDPA_SECTION_COUNT and text.startswith("SCHEDULE"):
            current = _UnitDraft(
                "NDPA",
                "Sch.",
                "Supplementary provisions relating to proceedings of the Council",
                None,
                line.page,
            )
            units.append(current)
            expected += 1  # nothing else is a section after this
            continue

        start = _NDPA_SECTION_START.match(text)
        if start and int(start.group(1)) == expected:
            number = expected
            current = _UnitDraft(
                "NDPA", f"s.{number}", titles.get(number), parts.get(number), line.page
            )
            units.append(current)
            expected += 1
            skipping_part_heading = False
            # Keep "(1) The objectives ..." and drop the "1.—" prefix.
            current.add(line, start.group(2))
            continue

        if _PART_HEADING.match(text):
            skipping_part_heading = True
            continue
        if skipping_part_heading and not has_lowercase(text):
            continue  # wrapped part heading such as "AND ITS GOVERNING COUNCIL"
        skipping_part_heading = False

        if current is not None:
            current.add(line)

    return [u.build(corpus_version) for u in units]


# --------------------------------------------------------------------------- #
# GAID
# --------------------------------------------------------------------------- #

GAID_ARTICLE_COUNT = 52
GAID_SCHEDULE_COUNT = 10
# Schedules split into numbered paragraphs. Only Schedule 7 is needed by the
# rule engine; other schedules are forms and templates, kept whole.
GAID_PARAGRAPH_SCHEDULES = {7}

_GAID_ARTICLE = re.compile(r"^Article (\d{1,2}): ?(.*)$")
_GAID_SCHEDULE = re.compile(r"^SCHEDULE (\d{1,2})$")
_GAID_SCHEDULE_INDEX = re.compile(r"^Schedule (\d{1,2}) ?[-–] ?(.+)$")
_GAID_PARAGRAPH = re.compile(r"^(\d{1,2})\. (\S.*)$")
_GAID_ORDINAL_DAY = re.compile(r"^\d{1,2}(st|nd|rd|th)$")


def _gaid_schedule_titles(lines: list[Line]) -> dict[int, str]:
    """Read schedule titles from the first index of schedules (before "AUTHORITY")."""
    titles: dict[int, str] = {}
    last: int | None = None
    for line in lines:
        if line.text.startswith("AUTHORITY:"):
            break
        if match := _GAID_SCHEDULE_INDEX.match(line.text):
            last = int(match.group(1))
            titles[last] = match.group(2).strip()
        elif last is not None and line.x0 > 100 and has_lowercase(line.text):
            titles[last] += f" {line.text}"  # wrapped entry, indented under its title
        else:
            last = None
    return titles


def _is_title_continuation(line: Line, heading: Line) -> bool:
    """Is ``line`` the wrapped second line of an article title?

    Usually it is indented under the heading (Art. 9 "Importance"). Art. 20's
    "Bases" is not indented, so a very short capitalised line also counts.
    Body text never qualifies: it opens with "(1)" or a full sentence.
    """
    if line.page != heading.page or SUBPROVISION_START.match(line.text):
        return False
    indented = line.x0 > heading.x0 + 15 and len(line.text) < 80
    short_word = len(line.text) < 25 and line.text[:1].isupper() and line.text[-1].isalpha()
    return indented or short_word


def _is_paragraph_title_continuation(line: Line, heading: Line) -> bool:
    """Is ``line`` the wrapped second line of a Schedule 7 paragraph title?

    The wrap is indented a little under the heading's number (Sch. 7 para. 6,
    "of Major Importance": heading at x=81, wrap at x=99). Body text starts
    further in (x=108) or opens with a list marker such as "a)", and title lines
    do not end with punctuation.
    """
    return (
        line.page == heading.page
        and not SUBPROVISION_START.match(line.text)
        and heading.x0 + 10 < line.x0 < heading.x0 + 25
        and line.text[-1:].isalnum()
    )


def parse_gaid(lines: list[Line], corpus_version: str) -> list[CorpusUnit]:
    """Group GAID lines into the preamble, articles 1-52, schedules 1-10 and the closing."""
    schedule_titles = _gaid_schedule_titles(lines)
    units: list[_UnitDraft] = []
    current: _UnitDraft | None = None
    expected_article = 1
    expected_schedule = 1
    expected_paragraph = 1
    in_schedules = False
    started = False
    heading: Line | None = None  # the last article or paragraph heading, for wrapped titles

    title_page = _UnitDraft("GAID", "Title", "Title page", None, lines[0].page)
    units.append(title_page)
    in_title_page = True

    for line in lines:
        text = line.text
        if in_title_page:
            if text == "ARRANGEMENT OF ARTICLES":
                in_title_page = False
            else:
                title_page.add(line)
            continue
        if not started:
            # "AUTHORITY: -" opens the body; a bare "AUTHORITY" is the contents page.
            if text.startswith("AUTHORITY:"):
                started = True
                current = _UnitDraft("GAID", "Preamble", "Authority and preamble", None, line.page)
                units.append(current)
                current.add(line)
            continue

        # ---- Articles ----------------------------------------------------- #
        if not in_schedules:
            article = _GAID_ARTICLE.match(text)
            if article and int(article.group(1)) == expected_article:
                current = _UnitDraft(
                    "GAID", f"Art. {expected_article}", article.group(2).strip(), None, line.page
                )
                units.append(current)
                expected_article += 1
                heading = line
                continue
            if heading is not None and current is not None and not current.lines:
                if _is_title_continuation(line, heading):
                    current.title = f"{current.title} {text}".strip()
                    continue
                heading = None
            if expected_article > GAID_ARTICLE_COUNT and text == "SCHEDULES TO":
                in_schedules = True  # an index of schedules follows; skip it
                current = None
                continue

        # ---- Schedules ---------------------------------------------------- #
        else:
            schedule = _GAID_SCHEDULE.match(text)
            if schedule and int(schedule.group(1)) == expected_schedule:
                number = expected_schedule
                current = _UnitDraft(
                    "GAID", f"Sch. {number}", schedule_titles.get(number), "Schedules", line.page
                )
                units.append(current)
                expected_schedule += 1
                expected_paragraph = 1
                continue
            schedule_number = expected_schedule - 1

            if schedule_number in GAID_PARAGRAPH_SCHEDULES:
                paragraph = _GAID_PARAGRAPH.match(text)
                if paragraph and int(paragraph.group(1)) == expected_paragraph:
                    current = _UnitDraft(
                        "GAID",
                        f"Sch. {schedule_number} para. {expected_paragraph}",
                        paragraph.group(2).strip(),
                        "Schedules",
                        line.page,
                    )
                    units.append(current)
                    expected_paragraph += 1
                    heading = line
                    continue
                if heading is not None and current is not None and not current.lines:
                    if _is_paragraph_title_continuation(line, heading):
                        current.title = f"{current.title} {text}"
                        continue
                    heading = None

            # The signature block after Schedule 10 is not part of any schedule.
            is_closing_start = _GAID_ORDINAL_DAY.match(text) or text.startswith(
                "Issued under my hand"
            )
            already_closing = current is not None and current.ref == "Closing"
            if schedule_number == GAID_SCHEDULE_COUNT and is_closing_start and not already_closing:
                current = _UnitDraft("GAID", "Closing", "Issue and signature", None, line.page)
                units.append(current)

        if current is not None:
            current.add(line)

    return [u.build(corpus_version) for u in units]
