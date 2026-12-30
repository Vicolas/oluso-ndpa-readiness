"""Registration and tier classification evaluation (brief Section 7).

Runs the classifier on every fictional organisation and compares each answer
with its ground truth, which was written from the GAID, not from Olùṣọ́. Reports
accuracy for each decision, whether the deciding provisions were cited, and a
confusion matrix of classes.
"""

from __future__ import annotations

from collections import Counter

from oluso.core.classification.models import Classification, Decision
from oluso.core.classification.rules import classify
from oluso.core.knowledge.references import ReferenceRegister
from oluso.core.organisation import GroundTruth, OrganisationProfile

FIELDS = ("act_applies", "major_importance", "registration", "tier", "registration_fee")
NO_CLASS = "no class"


def _fee(c: Classification) -> int | None:
    # A fee is part of the answer only where registration is certain.
    return (
        c.registration_fee.naira if c.registration_fee and c.registration is Decision.YES else None
    )


def _label(tier) -> str:
    return tier.value if tier is not None else NO_CLASS


def score(
    organisations: list[tuple[OrganisationProfile, GroundTruth]],
    register: ReferenceRegister | None = None,
) -> dict:
    rows = []
    for profile, truth in organisations:
        got = classify(profile.registration, register=register)
        want = truth.expected
        matches = {
            "act_applies": got.act_applies == want.act_applies,
            "major_importance": got.major_importance == want.major_importance,
            "registration": got.registration == want.registration,
            "tier": got.tier == want.tier,
            "registration_fee": _fee(got) == want.registration_fee_naira,
        }
        missing = [r for r in want.deciding_refs if r not in got.refs]
        rows.append(
            {
                "id": profile.id,
                "name": profile.name,
                "expected": {
                    "registration": want.registration.value,
                    "tier": _label(want.tier),
                    "fee": want.registration_fee_naira,
                },
                "got": {
                    "registration": got.registration.value,
                    "tier": _label(got.tier),
                    "fee": _fee(got),
                },
                "matches": matches,
                "all_correct": all(matches.values()) and not missing,
                "deciding_refs_missing": missing,
                "needs_confirmation": [f.code for f in got.needs_confirmation],
            }
        )
    n = len(rows)
    accuracy = {f: sum(r["matches"][f] for r in rows) / n for f in FIELDS}
    labels = sorted(
        {r["expected"]["tier"] for r in rows} | {r["got"]["tier"] for r in rows},
        key=lambda x: ("UHL", "EHL", "OHL", NO_CLASS).index(x),
    )
    cells = Counter((r["expected"]["tier"], r["got"]["tier"]) for r in rows)
    registration_labels = [d.value for d in Decision]
    registration_cells = Counter(
        (r["expected"]["registration"], r["got"]["registration"]) for r in rows
    )
    return {
        "organisations": n,
        "accuracy": accuracy,
        "all_correct": sum(r["all_correct"] for r in rows) / n,
        "deciding_refs_cited": sum(not r["deciding_refs_missing"] for r in rows) / n,
        "tier_confusion": {
            "labels": labels,
            "rows": [[cells[(e, g)] for g in labels] for e in labels],
        },
        "registration_confusion": {
            "labels": registration_labels,
            "rows": [
                [registration_cells[(e, g)] for g in registration_labels]
                for e in registration_labels
            ],
        },
        "results": rows,
    }


BEGIN = "<!-- BEGIN GENERATED: classification (make eval-classification) -->"
END = "<!-- END GENERATED: classification -->"


def _pct(value: float) -> str:
    return f"{value * 100:.0f}%"


def _matrix(title: str, confusion: dict) -> list[str]:
    labels = confusion["labels"]
    lines = [
        f"**{title}** (rows: expected from the law; columns: Olùṣọ́)",
        "",
        "| Expected \\ Olùṣọ́ | " + " | ".join(labels) + " |",
        "|---" * (len(labels) + 1) + "|",
    ]
    for label, row in zip(labels, confusion["rows"], strict=True):
        lines.append(f"| {label} | " + " | ".join(str(v) for v in row) + " |")
    return [*lines, ""]


def render_markdown(report: dict) -> str:
    meta, s = report["meta"], report["summary"]
    lines = [
        BEGIN,
        "",
        f"- Run {meta['date']}; {s['organisations']} fictional organisations "
        f"({meta['showcase']} showcase, {meta['eval']} evaluation), corpus "
        f"`{meta['corpus_version']}`. No model is involved: the classifier is rules only.",
        "- Expected results are written from the GAID for each archetype "
        "(`src/oluso/synthetic/archetypes.yaml`), never copied from Olùṣọ́'s output.",
        "",
        "| Check | Result |",
        "|---|---|",
        f"| Every decision right and deciding provisions cited | {_pct(s['all_correct'])} |",
        f"| Does the NDPA apply | {_pct(s['accuracy']['act_applies'])} |",
        f"| Of major importance | {_pct(s['accuracy']['major_importance'])} |",
        f"| Must register | {_pct(s['accuracy']['registration'])} |",
        f"| Class (UHL, EHL, OHL or none) | {_pct(s['accuracy']['tier'])} |",
        f"| Registration fee | {_pct(s['accuracy']['registration_fee'])} |",
        f"| Deciding provisions cited | {_pct(s['deciding_refs_cited'])} |",
        "",
        *_matrix("Class", s["tier_confusion"]),
        *_matrix("Must register", s["registration_confusion"]),
    ]
    wrong = [r for r in s["results"] if not r["all_correct"]]
    if wrong:
        lines += ["**Organisations with a wrong answer:**", ""]
        lines += [
            f"- {r['id']}: expected {r['expected']}, got {r['got']}; "
            f"missing {r['deciding_refs_missing'] or 'none'}"
            for r in wrong
        ]
        lines.append("")
    lines.append(END)
    return "\n".join(lines)


def replace_generated(document: str, block: str) -> str:
    start, end = document.index(BEGIN), document.index(END) + len(END)
    return document[:start] + block + document[end:]
