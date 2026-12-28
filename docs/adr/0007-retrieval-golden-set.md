# ADR 0007 — The retrieval golden set

- **Status:** Accepted (M2)
- **Date:** 2026-12-15

## Context
Retrieval quality has to be measured, not claimed (brief Section 7). A retrieval score is
only as good as its answer key, and an answer key written after seeing the retriever's output
tends to reward whatever the retriever already does.

## Decision
- **Labels before code.** `evals/retrieval/golden.yaml` was written and labelled from the
  corpus before any retriever existed: 57 questions written from the corpus (G01–G57), 10
  questions the project owner wrote in their own words (U01–U10) and 10 out-of-scope probes
  (X01–X10).
- **Whole-provision labels.** Each question lists the sections, articles or schedule
  paragraphs that answer it (`NDPA s.40`, `GAID Sch. 7 para. 3`); a retrieved chunk is
  correct when it belongs to one of them. Optional pinpoints (`NDPA s.40(2)`) help review
  and are not scored. A test proves every label resolves in the corpus.
- **Mixed styles:** plain-language, paraphrases that avoid the law's words, keyword-style and
  questions naming a provision, so no single style flatters one search method.
- **Held-out split.** Corpus-written questions alternate between *dev* (29, may be inspected
  while tuning) and *test* (28, held out; the headline numbers), stratified by style. The
  owner's questions are all held out and reported as their own group.
- **Out-of-scope probes** are not scored; their best retrieval scores are recorded to inform
  the "not found in the corpus" behaviour in Milestone 3.
- **Frozen by hash.** The file's SHA-256 is recorded in `golden.sha256`; a test and
  `make eval` refuse a changed file. A change means a new version and a new hash.
- **Provenance and review.** Every entry records `ai_proposed` and `human_reviewed`. The
  owner reviews each label in `docs/review/M02-golden-set-checklist.md`, and a test keeps
  `human_reviewed` equal to their "Y" answers. Until every entry is reviewed, every result is
  labelled **"provisional: answer key not yet human-reviewed"**.
- **Version `draft-1`** (2026-12-14) was frozen before the owner's review, at the owner's
  request, so that development could continue. Its results are provisional.

## Alternatives considered
- **Generate questions with an LLM from each chunk.** Cheap and large, but questions copied
  from a chunk's wording make retrieval look better than it is. Rejected.
- **Chunk-level labels.** Too brittle: re-chunking would invalidate the key. Provision-level
  labels survive chunking changes.
- **No held-out split.** Simpler, but invites tuning to the test. Rejected.

## Consequences
- With 28 held-out questions, one question moves hit@5 by about 3.6 points, so small
  differences are noise; the evaluation page says so.
- The same AI wrote and labelled the corpus questions. The owner's own questions and review
  are the checks on that bias.
