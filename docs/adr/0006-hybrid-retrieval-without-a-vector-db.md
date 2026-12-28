# ADR 0006 — Hybrid retrieval without a vector database

- **Status:** Accepted (M2)
- **Date:** 2026-12-15 (tuning added 2026-12-28)

## Context
Answers and gap findings must cite the NDPA section or GAID article they rely on, so retrieval
has to find the right provision for questions written two ways: in the law's own words
("Data Protection Compliance Organisation") and in a business owner's ("someone hacked our
email list"). The corpus is small (206 chunks), the project must cost nothing to run, and
Private Pilot Mode must work on one laptop without sending a user's questions anywhere.

## Decision
- **Two searches, fused.** BM25 keyword search (`rank-bm25` 0.2.2) finds exact legal wording;
  dense embeddings find meaning. Reciprocal Rank Fusion (k = 60, Cormack et al. 2009) merges
  the two rankings by position, so their different score scales never need weighting.
  Each search keeps 50 candidates before fusion.
- **Embedding model:** `BAAI/bge-small-en-v1.5` (MIT licence, 384 dimensions, about 67 MB) run
  on the CPU through `fastembed` 0.9.1 (ONNX Runtime, no PyTorch). BGE's query instruction
  ("Represent this sentence for searching relevant passages: ") is added to questions only;
  fastembed 0.9.1 does not add it itself (checked in its source), and a test proves it is
  added exactly once.
- **No vector database.** The whole index is `corpus/index/embeddings.npy` (212 × 384
  float32, about 320 KB, committed) plus a manifest. Search is one matrix product. BM25 is
  rebuilt in memory at start-up in milliseconds, so no pickle is committed.
- **Staleness is an error.** The manifest records the model id and the SHA-256 of
  `chunks.jsonl`; the retriever refuses an index that does not match (`StaleIndexError`), and
  a test fails until `make build-index` is re-run after a corpus change.
- **Reference boost.** When a question names a provision ("section 40", "Article 19"), the
  best chunk of that provision goes first. Kept because it improved hit@5 and MRR on both the
  dev and test questions and lowered nothing (`docs/evaluation.md`); `config/retrieval.yaml`
  can switch it off.
- **One chunk per provision.** Results keep only the best chunk of each section, article or
  schedule paragraph, so one long schedule cannot fill the top five.
- **Templates count for less.** The fused score of GAID Sch. 2, 4, 8 and 9 (blank forms whose
  everyday words match almost any question) is multiplied by 0.8, chosen on the dev questions
  only. A schedule named in the question is still boosted to the top.
- **Long chunks are embedded in parts.** The model reads at most 512 tokens. The four longer
  chunks get one index row per part, and a chunk scores as its best part. The parts exist only
  in the index: `chunks.jsonl`, BM25, results and citations keep the whole chunk.
- **Typed filters. The `Retriever` port takes `RetrievalFilters` (instrument, a section or
  article number range, unit ids) instead of a dict, so a misspelt filter is an error.
- **Offline Pilot Mode.** `make download-model` caches the model once in `.cache/fastembed/`
  (git-ignored). The embedder then loads with `local_files_only`: in Pilot Mode it never
  downloads, and a missing model fails with "run `make download-model`" instead of quietly
  reaching the network. Hugging Face telemetry is disabled. The pilot runbook (M10) must
  include `make download-model` as a setup step done while online.

## Alternatives considered
- **LanceDB, Chroma or OpenSearch.** Useful at scale; at 206 chunks they add a service or a
  dependency and nothing measurable. Swap path: replace `HybridRetriever` behind the same
  port with a LanceDB adapter (local) or Amazon OpenSearch Serverless (production), which
  also does BM25 + vector hybrid natively.
- **An embedding API (Gemini, Bedrock Titan).** Better models, but each question leaves the
  machine and free-tier limits apply. Rejected for Pilot Mode; possible behind the `Embedder`
  port later.
- **`bge-base-en-v1.5`** (about 210 MB). Probably a few points better; heavier on memory and
  cold start on Streamlit Community Cloud. Can be compared with one config change and a
  rebuilt index.
- **Dense only.** On the first run, dense alone matched or beat plain fusion on several
  measures, because BM25 alone is weak on plain-language questions. Fusion is kept because
  BM25 carries exact terms and numbers that small embedding models blur, and fusion plus the
  boost scored best on the held-out questions. Revisit with the reviewed answer key.

## Consequences
- No server, no API key and no cost for retrieval; the index diff is reviewable in git.
- `make build-index` must follow `make build-corpus` (enforced by the staleness test).
- Callers get the best passage of a provision, not all of it, and must fetch the whole unit
  from the corpus when they need it.
- A question answered only by a template can rank it lower than before (`docs/evaluation.md`).
- `rank-bm25` has had no release since 2022. It is about 200 lines and stable; if it ever
  breaks, BM25 is small enough to own.
