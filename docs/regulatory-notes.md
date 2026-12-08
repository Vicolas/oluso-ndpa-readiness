# Regulatory notes

Every encoded regulatory rule, its exact location in the corpus, and its test status.
Milestone 1 fills this in from the parsed PDFs. Until then, every entry is **unverified**.

Corpus as at: **8 December 2026** (`config/sources.yaml`).

## Encoded values awaiting verification

| Value | Where it is stored | Stated source | Status |
|---|---|---|---|
| CAR deadline: 31 March (next: 2027-03-31) | `config/deadlines.yaml` → `car_deadline` | GAID Art. 7(c) | Unverified (M1) |
| GAID reference `NDPC/NDP ACT-GAID/01/2025`, issued 20 March 2025 | `config/sources.yaml` | GAID cover page (per brief) | Unverified (M1) |

## Context only (not encoded, not in the corpus)

- **2026 CAR deadline extension.** Secondary reports state that the 2026 CAR deadline was
  extended from 31 March to **30 May 2026**. No NDPC notice to this effect is in the corpus, so
  it is **not** encoded: `car_deadline.extended_by_notice` is left empty. It is recorded here
  only to explain why `car_deadline` has an `extended_by_notice` field. If an NDPC notice is
  added to the corpus, cite it there.
- **GAID commencement date.** Secondary commentary reports 19 September 2025. To be checked
  against the corpus in M1; if no NDPC commencement notice is in the corpus, it is recorded as
  "per NDPC announcement".
