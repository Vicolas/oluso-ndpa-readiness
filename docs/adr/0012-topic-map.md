# ADR 0012 — A topic map of everyday words, fused into search

- **Status:** Accepted (follow-up to M3, after the first full live run)
- **Date:** 2026-12-31

## Context
The first full live run (30 December 2026) showed search missing the provision that
answers an everyday question even after the question was reworded in the law's terms:
outsourced payroll never reached the processor rules (NDPA s.29, GAID Art. 34), a lab's
test results never reached the sensitive-data rule (s.30), and sharing a guest list never
reached the lawful-basis rule (s.25). The rewording step depends on the model choosing the
right legal terms; when it chose wrongly, BM25 and the embeddings had nothing to find.

## Decision
- **A topic map** (`src/oluso/core/knowledge/topic_map.yaml`) lists, for each provision
  that sets a duty or a right, the everyday words people use for its subject ("payroll
  company", "vendor" → NDPA s.29; "test result", "medical" → s.30).
- **Search fuses it as a third ranking.** Provisions are ranked by how many of their
  phrases the question contains, each represented by its chunk most similar to the
  question, and fused with BM25 and the embeddings by RRF (`topic_map: true` in
  `config/retrieval.yaml`). No weights to tune.
- **It only helps search.** Answers still quote and cite the retrieved law and pass every
  check. A wrong phrase costs a slot in the results, never a wrong citation.
- **Kept on the dev questions' evidence:** dev hit@5 rose from 83% to 93% and MRR@10 from
  0.68 to 0.78 (`make eval`, docs/evaluation.md).

## How it was written, and the bias that leaves
Provision by provision through the NDPA and the GAID's articles and schedules, from each
provision's own subject. All of the owner's questions (U01 to U30) had been read before
the map was written, so none of them is a blind test of it. The Mac review (31 December)
found phrases that echoed their wording ("google search", "rider", "credit report",
"payroll company", "test result" and others); with those removed, the map finds a listed
provision for 5 of U21 to U30 and 5 of U11 to U19 (from 1 and 1 without it), and the dev
and held-out results do not change. The held-out test questions (G-series, test split)
were not looked at while writing it. A further set of questions written after this
change is the clean test.

The same review found NDPA s.49 matched to buying or selling data; s.49 covers only
failing to comply with a compliance order, so those phrases were removed.

## Consequences
- Changing the map changes search results, so `make eval` must be re-run, and the
  retrieval README row follows the results file (a test enforces it).
- The map is part of the product's knowledge, so it is reviewed like the register: a
  phrase pointing to the wrong provision is a defect.
