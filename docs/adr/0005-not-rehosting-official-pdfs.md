# ADR 0005 — Do not re-host the official PDFs

- **Status:** Accepted (M1)
- **Date:** 2026-12-09

## Context
The app needs the NDPA and GAID text. The official PDFs are published by the Federal Government
Printer and the NDPC. Re-hosting them would create a second, possibly stale copy of the law under
this project's name, and the documents can be amended or re-issued.

## Decision
- The PDFs live only in `corpus/raw/` on the developer's machine; the folder is git-ignored.
- `config/sources.yaml` records each document's local filename, its official NDPC page and its
  NDPC download URL. Code always reads file locations from there.
- The **processed text** (`corpus/processed/`) is committed, with an attribution notice and the
  SHA-256 hash of each source PDF in `manifest.json`, so anyone can confirm which official file
  the text came from. The Library (M8) links users to the NDPC for downloads.

## Alternatives considered
- **Commit the PDFs.** Simplest for a fresh clone; re-hosts official documents and risks
  serving an outdated version. Rejected.
- **Download the PDFs in CI or at app start.** Adds a network dependency on the NDPC website to
  every build and deploy, and breaks if a URL moves. Rejected; the committed processed text is
  enough for the app and the tests.

## Consequences
- A fresh clone runs the app and all tests without the PDFs. Only `make build-corpus` and the
  rebuild test need them, and the rebuild test is skipped when they are absent.
- To rebuild, a developer downloads the PDFs from the URLs in `config/sources.yaml`; the
  manifest hashes confirm they have the same files.
