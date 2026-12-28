"""Human-readable reports about the processed corpus and the reference register.

Used by ``scripts/inspect_corpus.py`` (``make inspect-corpus``) and by
``tests/test_regulatory_notes.py``, which fails if docs/regulatory-notes.md is
out of date with the register.
"""

from __future__ import annotations

import re

from oluso.adapters.corpus_files import load_chunks, load_manifest, load_units
from oluso.config import load_sources
from oluso.core.citations.refs import parse_ref
from oluso.core.citations.resolve import CorpusIndex
from oluso.core.knowledge.references import (
    CheckResult,
    ReferenceEntry,
    check_reference,
    load_reference_register,
    normalise_for_match,
)
from oluso.corpus.chunking import body_word_count

BEGIN = "<!-- BEGIN GENERATED: reference table (make inspect-corpus) -->"
END = "<!-- END GENERATED -->"
KEY_PROVISIONS = ["NDPA s.32", "GAID Art. 7(c)", "GAID Art. 10", "GAID Sch. 7 para. 1"]


def _index() -> CorpusIndex:
    return CorpusIndex(load_units(load_sources().processed_path()))


def check_all() -> list[tuple[ReferenceEntry, CheckResult]]:
    index = _index()
    return [(e, check_reference(e, index)) for e in load_reference_register().references]


def reference_table() -> str:
    rows = [
        "| Id | Reference | Page | Rule as encoded | Test passed | Human reviewed |",
        "|---|---|---|---|---|---|",
    ]
    for entry, result in check_all():
        test = "yes" if result.passed else "**FAIL**"
        reviewed = "yes" if entry.human_reviewed else "**no**"
        page = str(result.page) if result.page else "—"
        rows.append(
            f"| `{entry.id}` | {result.ref} | {page} | {entry.claim} | {test} | {reviewed} |"
        )
    return "\n".join(rows)


# --------------------------------------------------------------------------- #
# Writing test_passed into the register
# --------------------------------------------------------------------------- #

_ID_LINE = re.compile(r"^  - id: (\S+)$")
_TEST_LINE = re.compile(r"^    test_passed: (true|false)$")


def refresh_test_passed(register_yaml: str, passed: dict[str, bool]) -> str:
    """Rewrite each entry's ``test_passed`` line, leaving comments and layout alone."""
    out, current, seen = [], None, set()
    for line in register_yaml.splitlines(keepends=True):
        if m := _ID_LINE.match(line.rstrip("\n")):
            current = m.group(1)
        elif _TEST_LINE.match(line.rstrip("\n")) and current is not None:
            line = f"    test_passed: {'true' if passed[current] else 'false'}\n"
            seen.add(current)
        out.append(line)
    if missing := set(passed) - seen:
        raise ValueError(f"entries without a test_passed line: {sorted(missing)}")
    return "".join(out)


# --------------------------------------------------------------------------- #
# Human review checklist
# --------------------------------------------------------------------------- #

QUOTE_MAX_WORDS = 250


def quote_for_review(text: str, terms: list[str]) -> str:
    """The exact corpus text an entry relies on.

    The whole provision when it is short enough to read in a table cell; otherwise
    the clause (between semicolons or full stops) around each key term, joined by
    " … ". Whitespace is collapsed; words are never changed.
    """
    flat = re.sub(r"\s+", " ", text).strip()
    if len(flat.split()) <= QUOTE_MAX_WORDS:
        return flat
    # normalise_for_match keeps one character per character once whitespace is
    # collapsed, so positions in `lowered` are positions in `flat`.
    lowered = normalise_for_match(flat)
    spans: list[tuple[int, int]] = []
    for term in terms:
        at = lowered.find(normalise_for_match(term))
        if at < 0:
            continue
        start = max(flat.rfind(";", 0, at), flat.rfind(". ", 0, at)) + 1
        ends = [i for i in (flat.find(";", at), flat.find(". ", at)) if i >= 0]
        end = min(ends) + 1 if ends else len(flat)
        spans.append((start, end))
    merged: list[tuple[int, int]] = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return " … ".join(flat[a:b].strip() for a, b in merged)


def _page_of_excerpt(index: CorpusIndex, entry: ReferenceEntry, quote: str) -> int | None:
    """PDF page of the line on which ``quote`` begins."""
    unit = index.unit(entry.legal_ref)
    if unit is None:
        return None
    opening = normalise_for_match(" ".join(quote.split()[:6]))
    lines = unit.text.split("\n")
    for i in range(len(lines)):
        # A quote can start mid-line and run onto the next, so test a two-line window.
        window = normalise_for_match(" ".join(lines[i : i + 2]))
        if opening in window:
            return unit.line_pages[i]
    return None


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


_ROW = re.compile(r"^\| \d+ \| `(REF-[A-Z0-9-]+)` \|.*\| ([^|]*) \|$", re.M)


def checklist_answers(checklist: str) -> dict[str, str]:
    """The owner's answers in an existing checklist, by entry id (blank ones skipped)."""
    return {m.group(1): m.group(2).strip() for m in _ROW.finditer(checklist) if m.group(2).strip()}


def checklist_claims(checklist: str) -> dict[str, str]:
    """The claim each checklist row showed the owner, by entry id (as written in the cell)."""
    claims: dict[str, str] = {}
    for line in checklist.splitlines():
        if not re.match(r"^\| \d+ \| `REF-", line):
            continue
        cells = [c.strip() for c in re.split(r"(?<!\\)\|", line)]
        claims[cells[2].strip("`")] = cells[6]
    return claims


def _answer_summary(answers: dict[str, str]) -> str:
    total = len(load_reference_register().references)
    yes = sum(a.startswith("Y") for a in answers.values())
    no = sum(a.startswith("N") for a in answers.values())
    return f"**Answers recorded:** {yes} Y, {no} N, {total - yes - no} not yet answered."


def review_checklist(
    answers: dict[str, str] | None = None, claims: dict[str, str] | None = None
) -> str:
    """The checklist, carrying over any answers already given, by entry id.

    With ``claims`` (what each row showed when it was answered), an answer is carried
    over only if the claim is unchanged: a reworded claim goes back to the owner.
    """
    answers = dict(answers or {})
    if claims is not None:
        for entry in load_reference_register().references:
            if entry.id in answers and claims.get(entry.id) != _cell(entry.claim):
                del answers[entry.id]
    index = _index()
    out = [
        "# M01 human review checklist",
        "",
        "One row per entry in `src/oluso/core/knowledge/regulatory_references.yaml`.",
        "For each row, open the PDF at the page shown and check that the quoted text is",
        "really there and that it supports the claim. Write **Y** or **N** in the last",
        "column (add a word of explanation after an N).",
        "",
        "- Pages are PDF page numbers (the page counter in a PDF viewer), not printed",
        "  page numbers.",
        "- Quotes are the extracted text with line breaks joined. Long provisions are cut",
        '  to the clauses that contain the key terms, separated by " … ".',
        "- A **Y** lets me set `human_reviewed: true` for that entry. The rules engine (M4)",
        "  uses an entry only when `test_passed` and `human_reviewed` are both true.",
        "- Schedule 10 is a table that extraction flattens: for its fee rows",
        "  (`REF-CAR-FEE-*`), please also note which fee goes with which band.",
        "",
        _answer_summary(answers),
        "",
        "| # | Id | Reference | PDF page | Quoted text relied on | Claim | Confirmed (Y/N) |",
        "|---|---|---|---|---|---|---|",
    ]
    for n, entry in enumerate(load_reference_register().references, start=1):
        resolved = index.resolve(entry.legal_ref)
        if resolved is None:
            raise LookupError(f"{entry.id}: {entry.ref} not found in the processed corpus")
        quote = quote_for_review(resolved.text, entry.terms)
        if quote != re.sub(r"\s+", " ", resolved.text).strip():
            # An excerpt of a long unit: point at the page the excerpt is on.
            pages = str(_page_of_excerpt(index, entry, quote) or resolved.page)
        elif resolved.page_end != resolved.page:
            pages = f"{resolved.page}–{resolved.page_end}"
        else:
            pages = str(resolved.page)
        out.append(
            f"| {n} | `{entry.id}` | {entry.legal_ref} | {pages} | {_cell(quote)} "
            f"| {_cell(entry.claim)} | {_cell(answers.get(entry.id, ''))} |"
        )
    return "\n".join(out) + "\n"


def replace_generated(document: str, table: str) -> str:
    start, end = document.index(BEGIN), document.index(END)
    return document[: start + len(BEGIN)] + "\n" + table + "\n" + document[end:]


def review_sheet() -> str:
    sources = load_sources()
    processed = sources.processed_path()
    units, chunks = load_units(processed), load_chunks(processed)
    manifest = load_manifest(processed)
    index = CorpusIndex(units)
    by_size = sorted(chunks, key=body_word_count)

    out = [
        "# Corpus review sheet",
        "",
        "Generated by `make inspect-corpus`. Compare the excerpts below with the printed PDFs.",
        "",
        f"Corpus version: {manifest['corpus_version']} · as at {manifest['corpus_as_at']} · "
        f"parser {manifest['parser_version']}",
        "",
        "| Instrument | Units | Chunks | Source SHA-256 |",
        "|---|---|---|---|",
    ]
    for doc in manifest["documents"]:
        out.append(
            f"| {doc['short_name']} | {doc['units']} | {doc['chunks']} | `{doc['sha256']}` |"
        )

    for label, sample in (("Shortest", by_size[:5]), ("Longest", by_size[-5:])):
        out += ["", f"## {label} chunks", "", "| Chunk | Words | Pages |", "|---|---|---|"]
        for c in sample:
            out.append(f"| `{c.chunk_id}` | {body_word_count(c)} | {c.page}–{c.page_end} |")

    out += ["", "## Key provisions (full extracted text)"]
    for ref_text in KEY_PROVISIONS:
        found = index.resolve(parse_ref(ref_text))
        if found is None:
            raise LookupError(f"{ref_text} not found in the processed corpus")
        out += ["", f"### {ref_text} (page {found.page})", "", "```text", found.text, "```"]
    return "\n".join(out) + "\n"
