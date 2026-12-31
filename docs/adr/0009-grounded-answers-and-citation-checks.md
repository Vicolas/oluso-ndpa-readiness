# ADR 0009 — Grounded answers: the model judges scope, code checks citations

- **Status:** Accepted (M3), amended after the first live run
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
  - read level by level: a reference that leaves out a level ("s.34(b)", where the Act has
    s.34(1)(b) and s.34(2)(b)) is written out in full when only one sub-provision fits, and
    cut back to the whole provision when more than one does;
  - verified otherwise.
  Every change is listed under the answer, so the reader sees what was adjusted and why.
- **Figures must appear in the cited law** (`core/citations/support.py`). The first live run
  found a correct-looking answer ("notify within 72 hours") cited to a schedule that never
  says 72 hours. Every number, amount, percentage and time limit in a sentence must appear in
  a retrieved passage of a provision that sentence cites, and where a sub-provision is
  cited, in that sub-provision or the opening line of a level above it ("72 hours [NDPA
  s.40(1)]" fails, because the 72 hours are in s.40(2)); otherwise the sentence is removed
  and the reader is told. Numbers that only name provisions, sub-provision markers such as
  "(6)" and the instruments' years are ignored on both sides. Both sides are normalised the
  same way: number words become digits ("seventy-two" -> 72, except a lone "one"), and scale
  words are applied ("N10 million" -> 10000000, as the law writes "N10,000,000"). Before any
  check, typographic characters models like to write (non-breaking hyphens, en dashes in
  ranges, narrow spaces between digit groups) are turned into plain ones
  (`core/citations/typography.py`).
- **Search in the law's own words.** One extra model call (`core/prompts/search_queries.md`)
  rewrites the question into up to three short queries in the NDPA's and GAID's vocabulary.
  The prompt's list of terms is the instruments' defined terms (NDPA s.65, GAID Art. 52) and
  the GAID's abbreviations, not terms picked from the questions that failed, so the evaluation
  is not flattered on those questions.
  The question and the queries are searched together and fused by rank, keeping one passage
  per provision; a provision the question names stays first. If the call fails, Olùṣọ́
  searches with the question alone.
- **No claims of silence.** The prompt forbids saying the law "does not specify" something,
  because the model sees only some passages. Answers that still say so carry a caution.
- **Grouped citations** (`[NDPA s.31(2)-(3)]`, `[NDPA s.40(2), (5)]`) are expanded into
  single references before checking, and the prompt asks for one provision per reference.
- **No checked citation, no answer.** If nothing verified is left, the draft answer is withheld
  and the retrieved passages are shown instead.
- **User text is data.** The question is redacted for identifiers first
  (`core/privacy/redaction.py`), then sent inside `<question>` tags, with passages inside
  `<excerpts>` tags; the prompt tells the model to ignore instructions found inside them.
- **Short memory.** The last three answered exchanges are kept in session memory only. A
  follow-up question is searched together with the previous question.

## Consequences
- An answer can still overstate what a correctly cited provision says in words. The figures
  check catches wrong numbers only; the Milestone 9 groundedness evaluation samples for the rest.
- Each question costs two model calls instead of one. The demo's limit stays at 15 questions
  per session.
- Scope judgement depends on the model following instructions. `make eval-ask` measures it on
  the golden set's out-of-scope probes with the real providers.
- Because retrieval keeps one passage per provision, the model may not see all of a long
  provision. The validator never presents an unseen sub-provision as checked.

## Update (30 December 2026): fixes from the first full live run

The first complete live run (58 questions) found three failures the checks above let
through or caused:

- **Citations in other forms.** Eight of ten withheld answers cited in round brackets or
  in the sentence ("(NDPA s.34)", "GAID Art.27 lists"), which the check did not read, so
  good answers were withheld and plain-text references were shown unchecked. Both forms
  are now put in square brackets first (`core/citations/forms.py`) and checked like any
  other. A plain-text reference that fails the check is replaced by "a provision Olùṣọ́
  could not check", so the sentence still reads.
- **Claims that the law does not require something.** U06 told a microfinance bank the
  law does not require a licensed DPCO to file its audit return; GAID Art. 10(14) does.
  The model had seen only part of Art. 10. A passage can show what the law requires, not
  that nothing else does, so such a sentence is now kept only if a passage it cites says
  so itself ("need not", "exempt", "does not apply"); otherwise it is removed and listed
  under the answer (`core/citations/negatives.py`). Uncited ones are always removed, and so is
  any sentence saying a duty "can be ignored", whatever it cites. A power to exempt ("the
  Commission may exempt", NDPA s.44(6)) and "not of major importance" (GAID Sch. 7
  para. 4, which para. 1 can contradict) do not count as support (fixed 31 December after
  the live U09 reply kept its "can be ignored" by citing s.44(6)). This can remove a true
  sentence; that is the safer error.
- **Provisions the law leaves unclear.** An answer citing GAID Sch. 7 para. 4 (small
  traders and artisans, which para. 1 can contradict) or GAID Sch. 10 (the reversed EHL
  fee band) now carries that provision's caution (`core/knowledge/ask_cautions.yaml`),
  sending the reader to the NDPC or a DPCO, as the registration rules already do.

None of these changes the prompts or the search, so the saved live replies are checked
again without new model calls. Wrong reasoning that no deterministic check can catch
(U12, U13, U14) and search misses (U16, U17) need a prompt and search change and a new
live run; they are recorded in docs/evaluation.md as known weaknesses.
