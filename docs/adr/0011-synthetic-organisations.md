# ADR 0011 — Fictional organisations from archetypes, with ground truth written from the law

- **Status:** Accepted (M5)
- **Date:** 2026-12-29

## Context
Olùṣọ́ needs organisations to assess in the public demo and to measure itself against
(brief Section 6.4 and Section 7). Real organisations cannot be used: the demo must hold no
real personal data, and the evaluation needs a known right answer for each one. A known
answer is only worth something if it does not come from Olùṣọ́: an evaluation that compares
the classifier with its own output always passes.

## Decision
- **Archetypes hold what decides the result** (`src/oluso/synthetic/archetypes.yaml`):
  sector, listed type, a range of data-subject numbers inside one band, the para. 4 and
  para. 6 facts, and the **expected result, written from the GAID** with a sentence citing
  the provisions and the register entries the answer must cite. The expected results were
  written before the classifier was run on them.
- **The generator varies only what cannot change the result**: name, city, the exact staff
  and data-subject numbers inside the archetype's ranges, and which obligations are planted
  as gaps. It is seeded, so the committed set is reproducible byte for byte; a test
  regenerates it and compares.
- **Four showcase organisations** (fixed seeds and names: a microfinance bank, a payments
  fintech, a secondary school, a secondary-care hospital) and **one evaluation organisation
  per archetype** (29), covering every class by list, by numbers and by the four factors,
  each para. 1 trigger, organisations that are not of major importance, the household
  exemption, the exempt classes, and every case where the text points two ways (including
  exactly 1,000, exactly 5,000 and a number that is not known).
- **Names are invented and checked.** Showcase names were searched against real companies
  (one, close to a real payment gateway's name, was replaced before it was ever pushed).
  Evaluation names are invented words with a plain suffix; real words were dropped because
  several already name Nigerian businesses.
- **Each system names its own data, and each vendor names the system it serves.** A vendor
  outside Nigeria is a transfer abroad, so the two lists cannot disagree. Every organisation
  with staff also holds staff and payroll records.
- **Profiles describe organisations, never individuals.** No people's names, not even for
  staff roles. The data inventory (`inventory.csv`) lists datasets (system, whose data,
  categories, rough size, where stored, retention, shared with), never records. A test
  checks it holds no e-mail addresses or long digit runs. Evidence answers are consistent:
  a gap fails at one question and every later question builds on it, so it is "no" too. Every profile and ground truth
  carries the same fictional-organisation disclaimer.
- **Planted gaps only where the obligation certainly applies.** An obligation is planted only
  if its conditions are answered by the profile alone (`always`, or yes/no practice facts).
  Obligations that depend on the registration result (register, renew, file a CAR, appoint a
  DPO) are left to the classification and assessed in M6. Each gap shows in the evidence
  answers (at least one "no"), and where it can, in the profile itself (a vendor with no
  agreement, an inventory with retention "Not defined").
- **The profile model lives in `core/organisation.py`**, because the M6 agent assesses it;
  reading and writing files is an adapter (`adapters/organisation_files.py`), and the
  generator is offline tooling (`oluso/synthetic/`).

## Consequences
- `make generate-orgs` regenerates `data/showcase/` and `data/eval_orgs/`;
  `make eval-classification` scores the rules and writes
  `evals/results/classification_latest.json` and a generated section of
  `docs/evaluation.md`. Both run without a model, so they run in CI.
- The expected results and the rules come from the same builder's reading of the GAID, so a
  shared misreading would pass. The owner's review of the register, the Mac checks of each
  rule, and later a DPCO's review of the expected results are the guards.
- Names are invented, but an invented name can still match a real business by chance; the
  disclaimer says so.
