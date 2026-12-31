# Architecture

Olùṣọ́ is built in layers (ADR 0001): `core/` holds the domain (rules, checks, the agent's
steps) and imports no framework, model SDK or storage library; `adapters/` implement the
ports in `core/interfaces.py`; `services/` are the use cases the app calls; `app/` is the
Streamlit interface. A test fails if `core/` imports Streamlit, an LLM SDK or LangGraph.

## The agent

The Olùṣọ́ readiness agent assesses one organisation in seven steps
([ADR 0013](adr/0013-readiness-agent.md)). Each step is a plain function in
`src/oluso/core/agent/nodes.py`; `src/oluso/services/agent.py` wires them into a LangGraph
graph and records a trace of every run (counts and timings, never the organisation's
content).

| Step | What it does | Uses a model? |
|---|---|---|
| 1 Intake | Takes the structured profile; an optional free-text description, redacted, can fill facts the profile leaves unknown | Only for a description |
| 2 Classify | Registration, class and fees from the GAID Schedule 7 rules; the CAR date | No |
| 3 Applicability | Which obligations apply, may apply or do not apply | No |
| 4 Assess | Met, partially met, not met or unknown, from the evidence answers | No |
| 5 Explain | A plain-language explanation of each gap, citing the provisions that set the duty, checked like Ask the Law | Yes, with a rules fallback |
| 6 Prioritise | A 30/60/90-day plan, with the CAR deadline where it falls inside it | No |
| 7 Report | The `ReadinessReport`: score, findings, plan, citations, providers, limits, disclaimer | No |

The compiled graph, exported by `make agent-graph`:

<!-- BEGIN GENERATED: agent graph (make agent-graph) -->

```mermaid
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	intake(intake)
	classify(classify)
	applicability(applicability)
	assess(assess)
	explain(explain)
	prioritise(prioritise)
	report(report)
	__end__([<p>__end__</p>]):::last
	__start__ --> intake;
	applicability --> assess;
	assess --> explain;
	classify --> applicability;
	explain --> prioritise;
	intake --> classify;
	prioritise --> report;
	report --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc
```

<!-- END GENERATED: agent graph -->

## The whole system (target design, brief Section 3.1)

```mermaid
flowchart TD
    U["Visitor / business user"] --> UI["Streamlit UI"]
    UI -->|"Sample assessments"| PRE[("Pre-computed showcase<br/>(no API calls)")]
    UI -->|"Ask the Law"| QA["Grounded Q&A"]
    UI -->|"Run a readiness check"| G["Input guard<br/>fictional-data notice · PII redaction · session budget"]
    G --> N1
    subgraph OLUSO["Olùṣọ́ agent — LangGraph"]
        N1["1 · Intake"] --> N2["2 · Classify"] --> N3["3 · Applicability"] --> N4["4 · Assess"]
        N4 --> N5["5 · Explain gaps"] --> N6["6 · Prioritise"] --> N7["7 · Report"]
    end
    N2 -.-> K[("Knowledge layer<br/>Schedule 7 rules · obligations register")]
    N3 -.-> K
    N5 --> C[("NDPA 2023 + GAID 2025<br/>corpus")]
    QA --> R["Hybrid retriever<br/>BM25 + dense + topic map"] --> C
    N1 -.-> LLM
    N5 -.-> LLM
    QA -.-> LLM
    LLM["LLM router<br/>Gemini → Groq → local Ollama (pilot) → rules fallback"]
    N5 --> V["Citation, figures and claims checks"]
    QA --> V
    N7 --> D["Document generator (Milestone 7)"]
    OLUSO -.-> T[("Run trace<br/>no user content")]
```
