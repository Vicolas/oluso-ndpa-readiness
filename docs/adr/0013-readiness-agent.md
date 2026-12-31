# ADR 0013 — The readiness agent: rules first, a model only to read and to explain

- **Status:** Accepted (M6)
- **Date:** 2026-12-31

## Context
The brief (Section 6.5) asks for a LangGraph agent with seven steps that turns an
organisation's profile into a readiness report. The risk in a compliance tool is a model
deciding what the law requires or whether an organisation meets it. The registration rules
(M4) and the obligations register already answer those questions from confirmed sources.

## Decision
- **Steps are plain functions in `core/agent/nodes.py`**, tested on their own; LangGraph
  lives only in `services/agent.py`, which wires them into a linear graph and records the
  trace. `core/` may not import LangGraph (import-boundary test).
- **A model is used in two places only, and neither decides anything:**
  - *Intake* may read an optional free-text description, after redaction, and fill only
    facts the structured profile leaves unknown; a structured answer always wins.
  - *Explain* writes each gap's explanation from exactly the provisions the obligation's
    confirmed register entries point to (no search), and the text passes the same checks
    as Ask the Law: citations, figures, "need not" claims. If no model is available, the
    call fails, or no citation survives, the explanation is the register's own wording.
- **Classify, Applicability, Assess, Prioritise and the score are rules.** Assess reads the
  explicit yes/no evidence answers: all yes is met, all no is not met, a mix is partially
  met, none is unknown. An obligation that "may apply" is assessed if it has answers, and
  says what is not known.
- **The score is transparent and never rewards missing answers:** severity-weighted
  (high 3, medium 2, low 1) credit for met (1), partially met (0.5) and not met (0), over
  the obligations that could be assessed. Unknown obligations are left out and counted
  separately, and **no score is shown unless at least 70% of the applicable obligations, by
  severity weight, could be assessed** (the report says why and how much was covered), so
  answering one question and leaving the rest blank cannot score 100 (found on the Mac,
  31 December). The formula is stored in every report.
- **Outside tracing is always off.** LangGraph would send every step's state, the
  organisation's profile included, to an outside tracing service if `LANGSMITH_TRACING` or
  `LANGCHAIN_TRACING_V2` were set in the environment, a common developer setting. The
  graph always runs inside `tracing_context(enabled=False)`; a test sets both variables and
  fails if a tracer is created. Olùṣọ́'s own trace holds counts only.
- **Outside the Act, nothing applies.** For processing solely for personal or household
  purposes (NDPA s.3(1)) no obligation applies, not even those marked "always".
- **Every report carries the limits statement** from the brief, the disclaimer, the basis
  of the assessment, the providers and prompt version used, and the trace.
- **The plan** puts high-severity gaps that are not met in the first 30 days, other
  high-severity and medium gaps in 60, and low ones in 90; a CAR due within 90 days goes
  in the window it falls in.

## Consequences
- The agent always finishes, with or without a model, so the showcase is pre-computed with
  no API call (`make showcase-reports`), and gap detection is evaluated deterministically
  in CI (`make eval-gaps`). With explicit answers that evaluation tests the pipeline, not
  judgement; interpreting free-text answers with a model is measured by hand.
- Obligations that depend on the registration result (register, renew, CAR, DPO) have no
  evidence answers in the fictional profiles yet, so they show as unknown; the UI
  (Milestone 8) will ask for them.
