"""Check Ask the Law with a real provider (``make eval-ask``): refusals and citations.

Needs API keys in ``.env`` (or a local Ollama in Pilot Mode), the embedding model
(``make download-model``) and the index. It runs on the owner's machine, not in CI,
because it spends free-tier quota; ``make eval-ask`` switches the disk cache on so
a re-run only pays for questions it has not asked before.

Questions come from the frozen golden set:

- **out of scope** (X01-X10): Olùṣọ́ should decline ("not found" or "could not
  verify"). A provider error is reported separately, never counted as declining.
- **in scope** (the held-out test questions and the owner's questions): Olùṣọ́
  should answer, and should cite at least one provision the answer key lists.

Writes ``evals/results/ask_latest.json`` and the "Ask the Law" section of
``docs/evaluation.md``. Results carry the golden set's provisional label.
"""

from __future__ import annotations

import json
from datetime import date

import yaml

from oluso.adapters.session_store import InMemorySessionStore
from oluso.config import get_settings, project_root
from oluso.core.prompts import prompt_version
from oluso.core.qa.ask import AskStatus
from oluso.core.retrieval.golden import GoldenSet
from oluso.evaluation.retrieval import verified_hash
from oluso.services.ask import PROMPT, AskService

ROOT = project_root()
GOLDEN = ROOT / "evals" / "retrieval" / "golden.yaml"
GOLDEN_HASH = ROOT / "evals" / "retrieval" / "golden.sha256"
RESULTS = ROOT / "evals" / "results" / "ask_latest.json"
DOC = ROOT / "docs" / "evaluation.md"
# The owner wrote these after the Milestone 3 fixes, before seeing any scores, so they are
# the fair test of those fixes (golden set draft-2). Reported separately as well.
WRITTEN_AFTER_FIXES = {f"U{n}" for n in range(11, 20)} | {"X11"}
# Written after the first full live run (golden set draft-4). A fair test of prompt
# version 3; not a blind test of the topic map, which was written after they were read.
WRITTEN_AFTER_LIVE_RUN = {f"U{n}" for n in range(21, 31)}
BEGIN = "<!-- BEGIN GENERATED: ask (make eval-ask) -->"
END = "<!-- END GENERATED: ask -->"


def run(service: AskService, qid: str, question: str) -> dict:
    # A fresh session per question: no shared memory, and the demo limit never bites.
    outcome = service.ask(f"eval-{qid}", question)
    answer = outcome.answer
    if answer is None:
        return {"id": qid, "status": "error", "message": outcome.message}
    return {
        "id": qid,
        "status": answer.status.value,
        "answer": answer.answer,
        "citations": answer.citations,
        "flagged": [c.model_dump() for c in answer.flagged],
        "removed_statements": answer.removed_statements,
        "removed_claims": answer.removed_claims,
        "caution": answer.caution is not None,
        "search_queries": answer.search_queries,
        "search_issues": answer.search_issues,
        "retrieved": [s.ref for s in answer.sources],
        "provider": answer.provider,
        "model": answer.model,
    }


def share(rows: list[dict], test) -> float:
    return round(sum(1 for r in rows if test(r)) / len(rows), 4) if rows else 0.0


def _subset(ids: set[str], out_of_scope: list[dict], in_scope: list[dict]) -> dict:
    chosen_out = [r for r in out_of_scope if r["id"] in ids]
    chosen_in = [r for r in in_scope if r["id"] in ids]
    answered = [r for r in chosen_in if r["status"] == AskStatus.ANSWERED.value]
    return {
        "questions": len(chosen_out) + len(chosen_in),
        "out_of_scope_refused": share(
            chosen_out, lambda r: r["status"] in ("not_in_corpus", "unverified")
        ),
        "in_scope_answered": share(chosen_in, lambda r: r["status"] == "answered"),
        "in_scope_listed_provision_retrieved": share(chosen_in, lambda r: r["relevant_retrieved"]),
        "answered_citing_a_relevant_provision": share(answered, lambda r: r["cites_relevant"]),
    }


def main() -> None:
    golden_sha = verified_hash(GOLDEN, GOLDEN_HASH)
    golden = GoldenSet.model_validate(yaml.safe_load(GOLDEN.read_text(encoding="utf-8")))
    service = AskService(InMemorySessionStore())

    out_of_scope = [run(service, p.id, p.question) for p in golden.out_of_scope]
    in_scope_questions = [*golden.groups()["test"], *golden.user_written]
    in_scope = []
    for q in in_scope_questions:
        row = run(service, q.id, q.question)
        cited_units = {c.split("(", 1)[0] for c in row.get("citations", [])}
        row["relevant"] = list(q.relevant)
        row["cites_relevant"] = bool(cited_units & set(q.relevant))
        row["relevant_retrieved"] = bool(set(row.get("retrieved", [])) & set(q.relevant))
        in_scope.append(row)

    answered = [r for r in in_scope if r["status"] == AskStatus.ANSWERED.value]
    summary = {
        "out_of_scope_refused": share(
            out_of_scope, lambda r: r["status"] in ("not_in_corpus", "unverified")
        ),
        "in_scope_answered": share(in_scope, lambda r: r["status"] == "answered"),
        "in_scope_listed_provision_retrieved": share(in_scope, lambda r: r["relevant_retrieved"]),
        "answered_citing_a_relevant_provision": share(answered, lambda r: r["cites_relevant"]),
        "answers_with_a_citation_adjusted_or_removed": share(answered, lambda r: r["flagged"]),
        "answers_with_a_statement_removed_by_the_figures_check": share(
            answered, lambda r: r["removed_statements"]
        ),
        "answers_with_a_claim_removed_by_the_claims_check": share(
            answered, lambda r: r.get("removed_claims")
        ),
        "answers_with_a_caution": share(answered, lambda r: r["caution"]),
        "errors": sum(1 for r in out_of_scope + in_scope if r["status"] == "error"),
    }
    fresh = _subset(WRITTEN_AFTER_FIXES, out_of_scope, in_scope)
    after_live_run = _subset(WRITTEN_AFTER_LIVE_RUN, out_of_scope, in_scope)
    used = {f"{r['provider']} {r['model']}" for r in out_of_scope + in_scope if r.get("provider")}
    providers = sorted(used)
    results = {
        "date": date.today().isoformat(),
        "mode": get_settings().oluso_mode.value,
        "providers": providers,
        "prompt_version": prompt_version(PROMPT),
        "golden_version": golden.version,
        "golden_sha256": golden_sha,
        "answer_key_status": golden.answer_key_status,
        "summary": summary,
        "summary_written_after_the_fixes": fresh,
        "summary_written_after_the_live_run": after_live_run,
        "out_of_scope": out_of_scope,
        "in_scope": in_scope,
    }
    RESULTS.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    pct = lambda v: f"{v:.0%}"  # noqa: E731
    block = "\n".join(
        [
            BEGIN,
            "",
            f"**{golden.answer_key_status.capitalize()}.** "
            f"Run {results['date']} in {results['mode']} mode with "
            f"{', '.join(providers) or 'no provider'}; prompt version {results['prompt_version']}.",
            "",
            "| Check | Result |",
            "|---|---|",
            f"| Out-of-scope questions declined ({len(out_of_scope)}) | "
            f"{pct(summary['out_of_scope_refused'])} |",
            f"| In-scope questions answered ({len(in_scope)}) | "
            f"{pct(summary['in_scope_answered'])} |",
            f"| In-scope questions where a provision the answer key lists was retrieved | "
            f"{pct(summary['in_scope_listed_provision_retrieved'])} |",
            f"| Answers citing a provision the answer key lists | "
            f"{pct(summary['answered_citing_a_relevant_provision'])} |",
            f"| Answers where the citation check adjusted or removed a citation | "
            f"{pct(summary['answers_with_a_citation_adjusted_or_removed'])} |",
            f"| Answers where the figures check removed a statement | "
            f"{pct(summary['answers_with_a_statement_removed_by_the_figures_check'])} |",
            f"| Answers where the claims check removed a statement | "
            f"{pct(summary['answers_with_a_claim_removed_by_the_claims_check'])} |",
            f"| Answers carrying a caution | {pct(summary['answers_with_a_caution'])} |",
            f"| Provider errors | {summary['errors']} |",
            "",
            f"**Questions the owner wrote after the Milestone 3 fixes** ({fresh['questions']}: "
            "U11 to U19 and X11), a fair test of those fixes, but not of the topic map, which "
            "was written after they had been read (ADR 0012):",
            "",
            "| Check | Result |",
            "|---|---|",
            f"| Out-of-scope question declined | {pct(fresh['out_of_scope_refused'])} |",
            f"| In-scope questions answered | {pct(fresh['in_scope_answered'])} |",
            f"| Listed provision retrieved | {pct(fresh['in_scope_listed_provision_retrieved'])} |",
            f"| Answers citing a provision the answer key lists | "
            f"{pct(fresh['answered_citing_a_relevant_provision'])} |",
            "",
            f"**Questions the owner wrote after the first full live run** "
            f"({after_live_run['questions']}: U21 to U30). They test prompt version 3, but not "
            "the topic map blindly: it was written after they had been read (ADR 0012).",
            "",
            "| Check | Result |",
            "|---|---|",
            f"| In-scope questions answered | {pct(after_live_run['in_scope_answered'])} |",
            f"| Listed provision retrieved | "
            f"{pct(after_live_run['in_scope_listed_provision_retrieved'])} |",
            f"| Answers citing a provision the answer key lists | "
            f"{pct(after_live_run['answered_citing_a_relevant_provision'])} |",
            "",
            "Per-question results: `evals/results/ask_latest.json`.",
            "",
            END,
        ]
    )
    doc = DOC.read_text(encoding="utf-8")
    start, end = doc.index(BEGIN), doc.index(END) + len(END)
    DOC.write_text(doc[:start] + block + doc[end:], encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
