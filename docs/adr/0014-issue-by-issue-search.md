# ADR 0014 — Issue-by-issue search, ten passages, longer answers

- **Status:** Accepted (follow-up to M3, after the first full live run)
- **Date:** 2026-12-31

## Context
In the first full live run (30 December 2026), several answers missed the law although
search had found it. A replay of that night's saved search queries showed why:

- **Too few passages.** Ask the Law showed the model 6 passages. Questions that raise two
  or three issues (U14: sharing health records, keeping them, and who may see them) had
  more key provisions than places.
- **The rewrites outvoted the question.** The question and up to three model rewrites were
  fused with one vote each, so a rewrite that drifted (U16 searched "breach by processor"
  for a payroll question) could push out what the question itself had found.
- **Whole issues were dropped.** The rewrite step sometimes left out part of the question
  (U03 lost the "major importance" part).

The answers were not cut short: 35 answered questions ran from 37 to 256 words. The
200-word limit was Olùṣọ́'s own instruction.

## Decision
- **Search plan by issue.** The search prompt (version 3) lists each separate issue the
  question raises (up to four), with one or two queries each, and must not drop any part.
- **One vote per issue.** The question's own search is one ranked list; each issue's
  queries are fused into one more list. These are fused by RRF
  (`core/retrieval/selection.py`). An issue with two queries no longer outvotes one with
  one query, and the question keeps a vote of its own. A provision the question names
  still comes first.
- **Ten passages** (`retrieval_k: 10`, was 6), each search reading 20 results
  (`search_depth: 20`). Ten passages, the question and a 2,048-token answer fit Pilot
  Mode's 8,192-token local model.
- **Up to 300 words** (was 200), one short paragraph per issue (answer prompt version 3).
- **Output allowance unchanged.** `config/llm.yaml` already gives every provider 2,048
  output tokens (since 28 December), which the live run used; the adapters' own default
  of 1,024 applies only when no setting is passed. A 300-word answer is about 400 tokens,
  leaving room for a reasoning model to think first.

## Evidence (offline replay, `make replay-search`)
The 47 in-scope questions answered in the live run, with that night's queries, against
the current index. Share of answer-key provisions among the passages shown:

| Method | Provisions shown | Questions with every key provision shown |
|---|---|---|
| Before: everything fused, 6 passages | 66/94 (70%) | 28/47 |
| Everything fused, 10 passages | 76/94 (81%) | 34/47 |
| Now: one vote per issue, 10 passages | 76/94 (81%) | 34/47 |
| One vote per issue, 12 passages | 77/94 (82%) | 34/47 |
| Lists taken in turns, 10 passages | 72/94 (77%) | 30/47 |

**The whole gain comes from showing ten passages.** The saved queries are a flat list,
so in the replay each query stands for an issue, and one vote per issue then picks the
same passages, in the same order, as fusing everything (checked on the owner's Mac for
all 47 questions). The replay says nothing for or against one vote per issue; only a
live run with search prompt version 3, which groups queries by issue, can.

Of the questions whose answers missed the law, U14 and U16 now have every key provision
in the passages, and U03 gains GAID Art. 11. Still missing: GAID Sch. 7 para. 1 (U02),
Sch. 7 para. 3 (U03) and NDPA s.30 (U13, U14 with 6 passages). Whether search prompt
version 3 finds these can only be measured in a live run.

Answer key: provisional (not yet human-reviewed for the G questions).

## Alternatives considered
- **Taking the lists in turns** (the best of each list, then the second best of each):
  the first version of this change. Worse than fusion at the same number of passages
  (77% against 81% at 10; 68% against 70% at 6), so dropped.
- **Twelve passages:** one more provision than ten, at the cost of a fuller context for
  the local model. Ten kept.
- **A re-ranking model:** not available offline here (its download was refused), and a
  further model call or download per question. Can be tried on the owner's machine later.

## Limits and bias
- The replay's queries came from search prompt version 2, which did not group them by
  issue; each query stands for an issue. It measures how passages are chosen, not the
  new search prompt.
- The replay uses held-out test questions and the owner's questions, the only ones the
  live run asked. The method choice (fusion over turns) was made on these; the number of
  passages (10) was decided before the replay. A fresh live run is the real test.
- An example in search prompt version 3 ("whether something is allowed and how long
  records may be kept") is close to U11 and U14, and its line on registration fits U02
  and U03. Gains on those four questions overstate how well the prompt generalises.
- **Pilot Mode keeps 6 passages** (`pilot_retrieval_k`). Ten passages ran to 20,600
  characters for the longest question (U05); with the instructions and a 2,048-token
  answer that fills the local model's 8,192-token window, and Ollama cuts extra text
  silently.
- More passages give the model more to read, and more chances to quote the wrong one.
  The citation, figures and claims checks still apply to every sentence.
