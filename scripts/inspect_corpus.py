"""Refresh everything generated from the processed corpus and the reference register.

Usage: make inspect-corpus

Outputs
* src/oluso/core/knowledge/regulatory_references.yaml: each entry's ``test_passed``
  is rewritten from a fresh check against the corpus. ``human_reviewed`` is never
  touched: only the project owner sets it.
* corpus/processed/REVIEW.md: counts, shortest and longest chunks, and the full
  text of a few key provisions, to compare against the printed PDFs.
* docs/regulatory-notes.md: the table between the GENERATED markers.
* docs/review/M01-human-review-checklist.md: written only if it does not exist yet.
  Pass --checklist to rewrite it (e.g. after register entries change); answers
  already in the "Confirmed" column are carried over by entry id, but only where the
  entry's claim is unchanged. A reworded claim goes back to the owner for review.
"""

from __future__ import annotations

import sys

from oluso.config import load_sources, project_root
from oluso.core.knowledge.references import REGISTER_FILE, load_reference_register
from oluso.corpus.reports import (
    check_all,
    checklist_answers,
    checklist_claims,
    reference_table,
    refresh_test_passed,
    replace_generated,
    review_checklist,
    review_sheet,
)


def main() -> None:
    root = project_root()
    written = []

    register = root / "src" / "oluso" / "core" / "knowledge" / REGISTER_FILE
    passed = {entry.id: result.passed for entry, result in check_all()}
    register.write_text(refresh_test_passed(register.read_text("utf-8"), passed), "utf-8")
    load_reference_register.cache_clear()  # the table below must see the new values
    written.append(register)

    review = load_sources().processed_path() / "REVIEW.md"
    review.write_text(review_sheet(), encoding="utf-8")
    written.append(review)

    notes = root / "docs" / "regulatory-notes.md"
    notes.write_text(replace_generated(notes.read_text("utf-8"), reference_table()), "utf-8")
    written.append(notes)

    checklist = root / "docs" / "review" / "M01-human-review-checklist.md"
    if "--checklist" in sys.argv or not checklist.exists():
        old = checklist.read_text("utf-8") if checklist.exists() else ""
        # An answer survives only if its claim is unchanged; a reworded claim is re-asked.
        answers, claims = checklist_answers(old), checklist_claims(old)
        checklist.parent.mkdir(parents=True, exist_ok=True)
        checklist.write_text(review_checklist(answers, claims), encoding="utf-8")
        written.append(checklist)

    for path in written:
        print(f"Wrote {path.relative_to(root)}")
    failed = sorted(i for i, ok in passed.items() if not ok)
    if failed:
        print(f"FAILED reference checks: {', '.join(failed)}")
        sys.exit(1)


if __name__ == "__main__":
    main()
