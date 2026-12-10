# Processed corpus

Text extracted from official publications of the Federal Republic of Nigeria and the Nigeria
Data Protection Commission (NDPC):

- **Nigeria Data Protection Act, 2023**:
  [NDPC download](https://ndpc.gov.ng/wp-content/uploads/2024/03/Nigeria_Data_Protection_Act_2023.pdf)
- **NDP Act General Application and Implementation Directive (GAID) 2025**, NDPC/NDP ACT-GAID/01/2025:
  [NDPC download](https://ndpc.gov.ng/wp-content/uploads/2025/03/NDP-ACT-GAID-2025-MARCH-20TH.pdf)

The original PDFs are **not** redistributed here (see `docs/adr/0005-not-rehosting-official-pdfs.md`).
`manifest.json` records the SHA-256 hash of each source file. Processed text may contain
extraction errors: **verify against the official documents on the NDPC website.**

| File | Contents |
|---|---|
| `units.jsonl` | One record per citable provision (section, article, schedule, schedule paragraph) |
| `chunks.jsonl` | Retrieval-sized pieces of units, each starting with a heading line |
| `manifest.json` | Corpus version, as-at date, parser version, source hashes and counts |
| `REVIEW.md` | Human review sheet (counts, shortest and longest chunks, key provisions) |

Rebuild with `make build-corpus` (needs the PDFs in `corpus/raw/`), then `make inspect-corpus`.
Corpus as at 8 December 2026.
