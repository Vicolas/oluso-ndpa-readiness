"""Gap-detection evaluation (brief Section 7): does the assessment find the planted gaps?

Runs the agent on every fictional organisation and compares the gaps it reports with
each organisation's ground truth. Only obligations the ground truth covers are scored
(``gaps`` and ``met``): those certainly apply from the profile alone. Gaps reported on
other obligations are counted separately as "not scored", never as errors.

Without a model, the Assess step reads the explicit yes/no evidence answers, so this run
checks that the pipeline carries every answer to the right obligation and status. It does
not test judgement: reading free-text answers with a model is measured separately, by hand.
"""

from __future__ import annotations

from collections import defaultdict

from oluso.core.agent.models import ReadinessReport
from oluso.core.organisation import GroundTruth

BEGIN = "<!-- BEGIN GENERATED: gaps (make eval-gaps) -->"
END = "<!-- END GENERATED: gaps -->"


def category(obligation_id: str) -> str:
    """``OBL-SECURITY-002`` -> ``SECURITY``."""
    return obligation_id.split("-")[1]


def _prf(tp: int, fp: int, fn: int) -> dict[str, float | int]:
    precision = tp / (tp + fp) if tp + fp else 1.0
    recall = tp / (tp + fn) if tp + fn else 1.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"tp": tp, "fp": fp, "fn": fn, "precision": precision, "recall": recall, "f1": f1}


def score(results: list[tuple[ReadinessReport, GroundTruth]]) -> dict:
    counts: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
    rows = []
    not_scored = 0
    for report, truth in results:
        scored = set(truth.gaps) | set(truth.met)
        found = {a.obligation_id for a in report.gaps}
        tp, fp, fn = (
            found & set(truth.gaps),
            (found & scored) - set(truth.gaps),
            set(truth.gaps) - found,
        )
        not_scored += len(found - scored)
        for oid, bucket in [*((o, 0) for o in tp), *((o, 1) for o in fp), *((o, 2) for o in fn)]:
            counts[category(oid)][bucket] += 1
        rows.append(
            {
                "id": report.organisation_id,
                "planted": sorted(truth.gaps),
                "found": sorted(found & scored),
                "missed": sorted(fn),
                "false_alarms": sorted(fp),
            }
        )
    total = [sum(c[i] for c in counts.values()) for i in range(3)]
    return {
        "organisations": len(results),
        "overall": _prf(*total),
        "by_category": {cat: _prf(*c) for cat, c in sorted(counts.items())},
        "gaps_not_scored": not_scored,
        "results": rows,
    }


def render_markdown(report: dict) -> str:
    meta, s = report["meta"], report["summary"]
    o = s["overall"]
    lines = [
        BEGIN,
        "",
        f"- Run {meta['date']}; {s['organisations']} fictional organisations; agent without a "
        "model (Explain uses the register's wording). No network, no quota.",
        "",
        "| Check | Result |",
        "|---|---|",
        f"| Planted gaps found (recall) | {o['recall']:.0%} ({o['tp']} of {o['tp'] + o['fn']}) |",
        f"| Reported gaps that were planted (precision) | {o['precision']:.0%} |",
        f"| F1 | {o['f1']:.2f} |",
        f"| Gaps reported on obligations the ground truth does not cover | "
        f"{s['gaps_not_scored']} |",
        "",
        "| Category | Planted | Found | False alarms | F1 |",
        "|---|---|---|---|---|",
    ]
    for cat, c in s["by_category"].items():
        lines.append(f"| {cat} | {c['tp'] + c['fn']} | {c['tp']} | {c['fp']} | {c['f1']:.2f} |")
    lines += ["", END]
    return "\n".join(lines)


def replace_generated(document: str, block: str) -> str:
    start, end = document.index(BEGIN), document.index(END) + len(END)
    return document[:start] + block + document[end:]
