# ADR 0010 — Registration and tier rules as versioned data, decided by code

- **Status:** Accepted (M4)
- **Date:** 2026-12-28

## Context
Whether an organisation must register with the NDPC, in which class (UHL, EHL, OHL), and
what follows (fees, Compliance Audit Returns or annual renewal) is set out in GAID Schedule 7
and Schedule 10. These are rules, so the brief requires rule-based code, not model judgement
(Section 4.3). The text has gaps: bands that leave exactly 1,000 and 5,000 data subjects in no
band, cross-references to sub-paragraphs that do not exist, a fee band printed backwards, and
exceptions (para. 4) that can contradict the triggers (para. 1). The rules will change when
the NDPC issues new notices, and a white-label version must be able to update them as data.

## Decision
- **Rules are data.** `core/knowledge/registration_rules.yaml` holds the sectors, listed
  types, factor lists, volume bands, exempt classes and fees, each tied to the register entry
  that proves it. The classifier (`core/classification/rules.py`) contains no names, numbers
  or fees. A test keeps each list the same length as the corpus list its entry counts.
- **Obligations are data too.** `core/knowledge/obligations.yaml` lists 23 obligations with
  their sources, conditions, evidence questions and remediation hints. Conditions come from a
  closed set in `core/classification/applicability.py`.
- **Three answers, never a guess:** yes, no, or "needs professional confirmation", each with
  the findings and register entries behind it.
- **Never pick one.** Where two provisions point different ways, the answer is "needs
  professional confirmation" citing both: a para. 1 trigger against any para. 4 exception
  (the U09 rule, applied only where para. 4 fits; (a), (b) and (c) alike, as the law lists them
  with the same standing); listed types in two classes; fewer than four factors where no list
  or band decides.
- **The list decides a listed type's class, except upwards.** Numbers pointing to a lower class
  never move a named type down (shown as a note). Numbers pointing to a higher class give
  "needs professional confirmation", because read literally para. 3(1)(b) and (d) cover every
  organisation not on their own class's list (docs/regulatory-notes.md).
- **No band, no answer.** Exactly 1,000 or 5,000 data subjects get no class from numbers; a
  listed type keeps its list's class only if the band just above is not a higher class. The EHL CAR fee
  band printed "5,000-2,500" is read as 2,500-9,999 and always shown with its doubt.
- **Only confirmed sources decide.** A decision resting on a register entry that is not
  human-reviewed becomes "needs professional confirmation"; an obligation with an unreviewed
  source is listed as awaiting review and not assessed.
- **Unknown is not no.** An unanswered fact leaves a decision open or an obligation "may
  apply"; it never removes a duty. This includes the para. 4 facts (trader or artisan, staff
  count, routine files, data sharing) and the founding date behind the CAR date, which is
  stated as an assumption when missing.
- **Exemptions are narrow.** The para. 6 classes are exempt from registration only; the
  result reminds them that the NDPA still applies, and a faith-based organisation that
  religious beliefs are sensitive personal data.

## Consequences
- A new NDPC notice is a data change plus register entries and tests, not a code change.
- No rule runs on an unchecked source. The 30 entries added in this milestone were reviewed
  by the owner on 28 December 2026 before any of these rules could decide; an entry added or
  reworded later waits for review again.
- The classifier is deterministic and fully unit-tested, so the classification evaluation
  (M5) can run in CI with no model.
- Where the GAID is silent (whether exempt classes still file a CAR; which period Schedule 10
  counts data subjects over), the result says so rather than assuming.
