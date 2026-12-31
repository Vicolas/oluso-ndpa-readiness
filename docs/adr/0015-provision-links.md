# ADR 0015 — Provision links: one provision found brings the ones it depends on

- **Status:** Accepted (follow-up to M3, after the second live run)
- **Date:** 2026-12-31

## Context
The second live run (31 December 2026) showed answers that found one provision and
missed the provision it depends on. U02 (a guest house) and U03 (a school) both found
rules for organisations "of major importance" but not GAID Sch. 7 paras. 1 and 3, which
say who is of major importance and at which level. Without them, both answers were
wrong or poorly reasoned.

## Decision
- **Links from the law's own cross-references** (`core/retrieval/links.py`). A provision
  that names another ("Section 32 of the NDP Act", "Schedule 7", "Article 10") links to
  it, and an NDPA section links to the GAID articles that name it (GAID Art. 11 applies
  NDPA s.32). These come from the text and need no review. Sections and articles of the
  1999 Constitution are not read as NDPA links.
- **Links from defined terms** (`core/knowledge/provision_links.yaml`). One entry so far:
  a provision using "major importance" links to GAID Art. 8 and Sch. 7 paras. 1 and 3.
- **Three places, never more than half.** Ask the Law fills seven of its ten places as
  before, then gives up to three to provisions linked to those chosen, best-ranked
  provision first, and fills any left over as before (`link_passages: 3` in
  `config/llm.yaml`; Pilot Mode's six passages keep three for links).
- Answers still cite only what they were shown, and every check still applies.

## Evidence (offline replay of the 30 December queries, `make replay-search`)

| Method | All 47 questions | Without U02 and U03 |
|---|---|---|
| 10 passages, no links | 76/94 (81%) | 72/88 (82%) |
| 10 passages, 3 for links | 80/94 (85%) | 74/88 (84%) |
| 6 passages, no links (before) | 66/94 (70%) | 63/88 (72%) |
| 6 passages, 3 for links (Pilot Mode) | 70/94 (74%) | 66/88 (75%) |

With links, U02 and U03 have every key provision among the passages shown. U13's
NDPA s.30 is still missing: nothing in the question or its links points to the
sensitive-data rule.

Answer key: provisional (not yet human-reviewed for the G questions).

## Limits and bias
- The "major importance" entry was written after reading the live answers to U02 and
  U03, so the gain on those two overstates how links generalise. The fair figure is the
  column without them: 82% to 84%.
- The method (seven places plus three for links) was chosen before the replay and not
  tuned on it.
- Links can show the model a provision that is not relevant to the question. The answer
  prompt already tells it to use only passages that answer the question.
