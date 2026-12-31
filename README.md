# Olùṣọ́ — NDPA Readiness Agent

*Know where you stand before the audit.*

Olùṣọ́ (Yoruba: "watchman, guardian") is a readiness self-assessment agent for the
**Nigeria Data Protection Act 2023 (NDPA)** and the NDPC's **General Application and
Implementation Directive 2025 (GAID)**.

> **Status:** under construction. Working so far: the NDPA and GAID as tested, citable text;
> hybrid retrieval with a measured answer key; *Ask the Law*, grounded questions and
> answers with checked citations; and the registration rules (who must register, in which
> class, and what follows), decided by code with every answer cited. The full README, with the free-tier NB box, architecture,
> evaluation results and demo link, arrives in Milestone 11.

> **Disclaimer.** Olùṣọ́ is a portfolio project. It is not legal advice and not a licensed
> Data Protection Compliance Organisation (DPCO). Outputs are drafts for review by a qualified
> professional or a licensed DPCO. Regulatory content is based on the NDPA 2023 and GAID 2025
> as at 8 December 2026; verify against current NDPC publications.

## Measured so far

| Evaluation | Result | Status |
|---|---|---|
| Retrieval (hybrid BM25 + embeddings, 28 held-out questions) | hit@5 75%, MRR@10 0.66 | **Provisional: answer key not yet human-reviewed** |
| Registration and tier rules (33 fictional organisations) | all decisions right for 100% | Expected results written from the GAID; not yet reviewed by the owner |
| Gap detection (agent without a model) | recall 100%, precision 100% | Tests the pipeline with explicit yes/no answers, not judgement (docs/evaluation.md) |

Method, all configurations and known weaknesses: [docs/evaluation.md](docs/evaluation.md).

## Quickstart (local)

Requires Python 3.12 and `make`.

```bash
make setup           # create .venv, install dependencies and git hooks
make download-model  # once, online: cache the embedding model (then works offline)
make test            # run the tests
make lint            # ruff + secrets scan
make run             # open the app at http://localhost:8501
make eval-ask        # Ask the Law with real providers (needs keys in .env; spends quota)
```

*Ask the Law* needs at least one AI provider: copy `.env.example` to `.env` and add a free
Gemini or Groq key and model name. Without one, the page still runs and says no provider is
available. Private Pilot Mode (`make run-pilot`) uses a local Ollama model instead.

The official NDPA and GAID PDFs are not included in this repository. See
`config/sources.yaml` for the NDPC download links and the local paths the code expects.

## Licence

MIT. See [LICENSE](LICENSE). Built by
[Victory Odianosen](https://www.linkedin.com/in/victory-agbonighale/) ·
[GitHub](https://github.com/Vicolas).
