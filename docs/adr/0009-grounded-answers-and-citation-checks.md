# ADR 0009 — Grounded answers: the model judges scope, code checks citations

- **Status:** Accepted (M3)
- **Date:** 2026-12-28

## Context
Ask the Law must answer only from the NDPA 2023 and GAID 2025, cite every statement, and say
"not found in the NDPA/GAID corpus" rather than answer from model knowledge (brief Section
4.3). The retrieval evaluation (`docs/evaluation.md`) showed that the best retrieval scores of
in-scope and out-of-scope questions overlap, so a score threshold cannot decide whether the
corpus answers a question.

## Decision
- **One model call decides scope and answers.** The prompt (`core/prompts/ask_the_law.md`,
  versioned) shows the model only the retrieved passages and asks for JSON:
  `{"answerable": bool, "answer": str}`. `answerable: false` produces the standard "not found"
  reply. Doing both in one call halves free-tier usage compared with a separate check.
- **Citations are inline and canonical,** e.g. `[GAID Art. 10(14)]`, in the same form as the
  reference register and the golden set (`core/citations/refs.py`).
- **A deterministic validator checks every citation** (`core/citations/validator.py`):
  - removed if it is not a valid reference, not in the corpus, or not among the passages
    retrieved for this question;
  - cut back to the whole provision if it names a sub-provision that does not exist, or one
    whose opening line is not in the passage the model was shown;
  - verified otherwise.
  Every change is listed under the answer, so the reader sees what was adjusted and why.
- **No checked citation, no answer.** If nothing verified is left, the draft answer is withheld
  and the retrieved passages are shown instead.
- **User text is data.** The question is redacted for identifiers first
  (`core/privacy/redaction.py`), then sent inside `<question>` tags, with passages inside
  `<excerpts>` tags; the prompt tells the model to ignore instructions found inside them.
- **Short memory.** The last three answered exchanges are kept in session memory only. A
  follow-up question is searched together with the previous question.

## Consequences
- An answer can still overstate what a correctly cited provision says. The deterministic
  check cannot see that; the Milestone 9 groundedness evaluation samples for it.
- Scope judgement depends on the model following instructions. `make eval-ask` measures it on
  the golden set's out-of-scope probes with the real providers.
- Because retrieval keeps one passage per provision, the model may not see all of a long
  provision. The validator never presents an unseen sub-provision as checked.
