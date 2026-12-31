"""Run the Olùṣọ́ agent: the seven steps of ``core/agent/nodes.py`` as a LangGraph graph.

LangGraph makes the flow explicit and inspectable: each step is a node, the graph is
exported as a Mermaid diagram for the docs, and every node's run is recorded in the
trace (counts and timings only, never the organisation's content).

``use_model=False`` runs every step without a model (Explain uses the register's own
wording). That is how the pre-computed showcase and the gap-detection evaluation run:
no network, no quota, the same result every time.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from datetime import UTC, date, datetime
from functools import lru_cache
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context

from oluso.adapters.corpus_files import load_chunks
from oluso.config import load_sources
from oluso.core.agent.models import ProviderUse, ReadinessReport, TraceStep
from oluso.core.agent.nodes import (
    applicability_step,
    assess,
    classify_step,
    explain,
    intake,
    prioritise,
    score,
)
from oluso.core.classification.applicability import load_obligations
from oluso.core.knowledge.references import ReferenceRegister, load_reference_register
from oluso.core.llm.router import ProviderRouter
from oluso.core.models import Chunk
from oluso.core.organisation import OrganisationProfile
from oluso.core.prompts import load_prompt, prompt_version
from oluso.core.retrieval.models import unit_label
from oluso.services.ask import get_corpus_index
from oluso.services.registration import assess_registration

NODES = ("intake", "classify", "applicability", "assess", "explain", "prioritise", "report")
BASIS = (
    "Declared facts and answers to the evidence questions in the organisation's profile, "
    "read against the obligations register (each obligation cites confirmed provisions of "
    "the NDPA 2023 and GAID 2025) and the GAID Schedule 7 registration rules."
)


class AgentState(TypedDict, total=False):
    profile: OrganisationProfile
    description: str | None
    filled: tuple[str, ...]
    classification: Any
    car_due: date | None
    car_rule: str | None
    applicability: Any
    assessments: list
    explanations: list
    plan: list
    providers: list[ProviderUse]
    trace: list[TraceStep]
    report: ReadinessReport


@lru_cache
def _chunks_by_unit() -> Mapping[str, tuple[Chunk, ...]]:
    grouped: dict[str, list[Chunk]] = {}
    for chunk in load_chunks(load_sources().processed_path()):
        grouped.setdefault(unit_label(chunk), []).append(chunk)
    return {unit: tuple(chunks) for unit, chunks in grouped.items()}


def _timed(name: str, step: Callable[[AgentState], dict], summary: Callable[[dict], dict]):
    def node(state: AgentState) -> dict:
        start = time.perf_counter()
        update = step(state)
        elapsed = round((time.perf_counter() - start) * 1000)
        trace = [
            *state.get("trace", []),
            TraceStep(node=name, milliseconds=elapsed, summary=summary(update)),
        ]
        return {**update, "trace": trace}

    return node


def build_graph(
    router: ProviderRouter | None,
    register: ReferenceRegister,
    today: date,
    established_on: date | None = None,
):
    """The compiled graph. ``router`` None: no step uses a model."""
    corpus = get_corpus_index()
    hints = {o.id: o.remediation_hint for o in load_obligations().obligations}
    intake_prompt, explain_prompt = load_prompt("intake"), load_prompt("explain_gap")

    def do_intake(state: AgentState) -> dict:
        result = intake(state["profile"], state.get("description"), router, intake_prompt)
        providers = list(state.get("providers", []))
        if result.provider:
            providers.append(
                ProviderUse(
                    provider=result.provider,
                    model=result.model or "",
                    data_left_machine=result.data_left_machine,
                )
            )
        return {"profile": result.profile, "filled": result.filled, "providers": providers}

    def do_classify(state: AgentState) -> dict:
        outcome = assess_registration(state["profile"].registration, established_on, today)
        car = outcome.car_date
        return {
            "classification": classify_step(state["profile"], register),
            "car_due": car.due if car else None,
            "car_rule": car.rule if car else None,
        }

    def do_applicability(state: AgentState) -> dict:
        return {
            "applicability": applicability_step(state["classification"], state["profile"], register)
        }

    def do_assess(state: AgentState) -> dict:
        return {"assessments": assess(state["applicability"], state["profile"].evidence, register)}

    def do_explain(state: AgentState) -> dict:
        gaps = [a for a in state["assessments"] if a.is_gap]
        explanations, used = explain(gaps, hints, _chunks_by_unit(), corpus, router, explain_prompt)
        providers = list(state.get("providers", []))
        providers += [ProviderUse(provider=p, model=m, data_left_machine=d) for p, m, d in used]
        return {"explanations": explanations, "providers": providers}

    def do_prioritise(state: AgentState) -> dict:
        return {"plan": prioritise(state["assessments"], hints, state.get("car_due"), today)}

    def do_report(state: AgentState) -> dict:
        profile = state["profile"]
        applicability = state["applicability"]
        providers = tuple(dict.fromkeys(state.get("providers", [])))
        report = ReadinessReport(
            organisation_id=profile.id,
            organisation_name=profile.name,
            generated_at=datetime.now(UTC),
            assessment_basis=BASIS,
            classification=state["classification"],
            car_due=state.get("car_due"),
            car_rule=state.get("car_rule"),
            assessments=tuple(state["assessments"]),
            not_applicable=tuple((o.id, reason) for o, reason in applicability.not_applicable),
            awaiting_review=tuple(o.id for o in applicability.awaiting_review),
            explanations=tuple(state["explanations"]),
            plan=tuple(state["plan"]),
            score=score(state["assessments"]),
            providers=providers,
            prompt_version=prompt_version("explain_gap") if providers else None,
        )
        return {"report": report}

    def counts(key: str) -> Callable[[dict], dict]:
        return lambda update: {key: len(update.get(key, []))}

    steps: dict[str, tuple[Callable, Callable]] = {
        "intake": (
            do_intake,
            lambda u: {"facts_filled_from_description": len(u.get("filled", ()))},
        ),
        "classify": (
            do_classify,
            lambda u: {
                "registration": u["classification"].registration.value,
                "tier": u["classification"].tier.value if u["classification"].tier else "none",
            },
        ),
        "applicability": (
            do_applicability,
            lambda u: {
                "applicable": len(u["applicability"].applicable),
                "not_applicable": len(u["applicability"].not_applicable),
                "awaiting_review": len(u["applicability"].awaiting_review),
            },
        ),
        "assess": (
            do_assess,
            lambda u: {
                "assessed": len(u["assessments"]),
                "gaps": sum(1 for a in u["assessments"] if a.is_gap),
            },
        ),
        "explain": (
            do_explain,
            lambda u: {
                "explanations": len(u["explanations"]),
                "written_by_model": sum(1 for e in u["explanations"] if e.source == "model"),
            },
        ),
        "prioritise": (do_prioritise, counts("plan")),
        "report": (do_report, lambda u: {"score": str(u["report"].score.value)}),
    }

    graph = StateGraph(AgentState)
    for name in NODES:
        step, summary = steps[name]
        graph.add_node(name, _timed(name, step, summary))
    graph.add_edge(START, NODES[0])
    for a, b in zip(NODES, NODES[1:], strict=False):
        graph.add_edge(a, b)
    graph.add_edge(NODES[-1], END)
    return graph.compile()


def run_assessment(
    profile: OrganisationProfile,
    *,
    description: str | None = None,
    router: ProviderRouter | None = None,
    register: ReferenceRegister | None = None,
    today: date | None = None,
    established_on: date | None = None,
) -> ReadinessReport:
    """Assess one organisation end to end. ``router`` None: no model is used."""
    graph = build_graph(
        router, register or load_reference_register(), today or date.today(), established_on
    )
    # LangGraph would send every step's state, the organisation's profile included, to an
    # outside tracing service if LANGSMITH_TRACING or LANGCHAIN_TRACING_V2 were set in the
    # environment. Olùṣọ́ keeps its own trace (counts only), so outside tracing is always off.
    with tracing_context(enabled=False):
        state = graph.invoke({"profile": profile, "description": description, "trace": []})
    report: ReadinessReport = state["report"]
    return report.model_copy(update={"trace": tuple(state["trace"])})


def mermaid() -> str:
    """The compiled graph as a Mermaid diagram, for docs/architecture.md."""
    graph = build_graph(None, load_reference_register(), date.today())
    return graph.get_graph().draw_mermaid()
