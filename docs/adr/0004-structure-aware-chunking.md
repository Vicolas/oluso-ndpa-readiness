# ADR 0004 — Structure-aware chunking

- **Status:** Accepted (M1)
- **Date:** 2026-12-09

## Context
Every answer and gap finding must cite a specific NDPA section or GAID article, and a citation
validator must confirm that the cited provision exists and was retrieved (brief Section 4.3).
Generic fixed-size chunking cuts across provisions, so a chunk can hold the end of Art. 9 and the
start of Art. 10 and no single citation describes it.

## Decision
Two layers of output, both committed to `corpus/processed/`:

1. **Units** (`units.jsonl`): one per citable provision, whole: NDPA s.1–s.66 and its Schedule;
   the GAID title page, preamble, Art. 1–52, Schedules 1–10 (Schedule 7 also split into its
   paragraphs 1–7), and the closing signature block. Units are what references resolve against.
   Inside a unit, each sub-provision (`(14)`, `(c)`, `c)`, `iv.`) starts a new line, which is what
   lets `GAID Art. 10(14)` resolve to its exact words.
2. **Chunks** (`chunks.jsonl`): retrieval-sized pieces of units.
   - A chunk **never crosses a unit boundary**, so each chunk has exactly one citation.
   - Units up to **350 words** stay whole.
   - Longer units split at sub-provision boundaries, packed greedily up to 350 words.
   - **Overlap:** a follow-on chunk repeats the previous chunk's last block if it is short
     (≤ 80 words).
   - Walls of text with no markers (form-like schedules) split into sentence groups, then by
     word count; lines also break at page boundaries so chunk page numbers stay accurate.
   - Every chunk starts with a heading line, e.g.
     `GAID Art. 10 — Filing of NDP Act Compliance Audit Returns with the Commission`.

**The sequence guard.** A new section, article or schedule paragraph is recognised only if its
number is the next expected one, and a numbered sub-provision only if it is in sequence. This
removes false matches such as a sentence wrapping to "(12) calendar months" without fragile
heuristics, and the tests check that every expected number was found.

**Titles.** NDPA titles come from the Act's own "Arrangement of Sections"; GAID titles from the
article headings and the schedule index.

## Alternatives considered
- **Fixed-size token windows.** Simple but breaks citation integrity. Rejected.
- **Whole units only.** Some units (Sch. 2 at ~3,300 words) are far beyond a small embedding
  model's 512-token window. Rejected.
- **Token counts with a tokenizer.** More precise; adds a dependency and ties chunking to one
  embedding model. Word counts (350 words ≈ 450–500 tokens) are deterministic and good enough.

## Consequences
- Retrieval results map one-to-one to citations; the validator (M3) can check "was this
  provision retrieved?" by unit id.
- Small units produce short chunks (the shortest is 12 words: NDPA s.66, the citation section).
- The processed corpus is about 650 KB, small enough to commit.
