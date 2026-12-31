"""Live-run fixes (30 December): citations in other forms, "need not" claims, unclear provisions.

The drafts quoted here are the live run's own (docs/evaluation.md), so the tests check the
failures that were actually seen.
"""

from __future__ import annotations

import json
from functools import lru_cache

from oluso.adapters.corpus_files import load_chunks, load_units
from oluso.adapters.llm.fake import FakeProvider
from oluso.config import load_sources
from oluso.core.citations.forms import INLINE_MARK, UNCHECKED, bracket_citations
from oluso.core.citations.negatives import check_negative_claims
from oluso.core.citations.refs import parse_ref
from oluso.core.citations.resolve import CorpusIndex
from oluso.core.citations.validator import validate_citations
from oluso.core.llm.router import ProviderRouter
from oluso.core.prompts import load_prompt, prompt_version
from oluso.core.qa.ask import AskStatus, AskTheLaw
from oluso.core.qa.cautions import cautions_for, load_cautions


@lru_cache
def corpus() -> CorpusIndex:
    return CorpusIndex(load_units(load_sources().processed_path()))


@lru_cache
def chunks() -> dict:
    return {c.chunk_id: c for c in load_chunks(load_sources().processed_path())}


def passages(*ids: str):
    return [chunks()[i] for i in ids]


class FixedRetriever:
    def retrieve(self, query, k=5, filters=None):
        return passages("gaid-sch-7-para-4-01", "ndpa-s-44-01")[:k]


# --- citations in round brackets or plain text ------------------------------------------


def test_round_brackets_holding_only_references_become_square() -> None:
    text = "A copy must be given (NDPA s.34(1); GAID Art. 27). It is free (see the Act)."
    assert bracket_citations(text) == (
        "A copy must be given [NDPA s.34(1); GAID Art. 27]. It is free (see the Act)."
    )


def test_a_reference_in_the_sentence_is_bracketed_where_it_stands() -> None:
    text = "They must give the information listed in GAID Art.27, such as names."
    assert bracket_citations(text) == (
        f"They must give the information listed in [{INLINE_MARK}GAID Art. 27], such as names."
    )


def test_square_brackets_and_unnamed_instruments_are_left_alone() -> None:
    text = "Notify the Commission [NDPA s.40(2)]. Section 34 of the Act gives access."
    assert bracket_citations(text) == text


def test_withheld_answer_with_round_bracket_citation_is_now_checked() -> None:
    # U15 was withheld only because it wrote "(NDPA s.34)".
    draft = "A data subject may obtain a copy of their personal data (NDPA s.34)."
    checked = validate_citations(bracket_citations(draft), passages("ndpa-s-34-01"), corpus())
    assert checked.text == "A data subject may obtain a copy of their personal data [NDPA s.34]."
    assert checked.checks[0].status == "verified"


def test_unchecked_provision_named_in_a_sentence_says_so() -> None:
    # U16 named "GAID Art.27" in plain text; Art. 27 was retrieved there, so try one that
    # was not: the words stay readable and say the reference was not confirmed.
    draft = "They must give the information listed in GAID Art. 27, such as names [NDPA s.34]."
    checked = validate_citations(bracket_citations(draft), passages("ndpa-s-34-01"), corpus())
    assert checked.text == (
        f"They must give the information listed in {UNCHECKED}, such as names [NDPA s.34]."
    )


# --- "the law does not require" ----------------------------------------------------------

U06 = (
    "For entities classified as major importance a Compliance Audit Return must be filed "
    "annually [GAID Art. 10(6)]. The provisions do not require the audit or the CAR to be "
    "performed or lodged by a licensed third-party; the controller or processor itself is the "
    "party that must carry out the audit and file the return [GAID Art. 10(1); NDPA s.33]."
)


def test_unsupported_claim_that_the_law_does_not_require_something_is_removed() -> None:
    # U06, the live run's most serious error: GAID Art. 10(14) requires a licensed DPCO.
    result = check_negative_claims(U06, passages("gaid-art-10-01", "ndpa-s-33-01"))
    assert result.text.startswith("For entities classified as major importance")
    assert len(result.removed) == 1 and "do not require" in result.removed[0]


def test_uncited_claim_that_something_can_be_ignored_is_removed() -> None:
    # U09 ended "meaning registration can be ignored under the current provisions".
    text = "Small traders are listed [GAID Sch. 7 para. 4]. Registration can be ignored."
    result = check_negative_claims(text, passages("gaid-sch-7-para-4-01", "ndpa-s-44-01"))
    assert result.removed == ("Registration can be ignored.",)


def test_live_u09_sentence_citing_a_power_to_exempt_is_removed() -> None:
    # The live reply cited NDPA s.44(6), "The Commission may exempt ...": a power, not an
    # exemption, and "can be ignored" is never supported whatever is cited.
    live = (
        "While [NDPA s.44(6)] allows the Commission to exempt classes of controllers or "
        "processors from registration, the guidance already classifies small traders like "
        "yours as not of major importance, meaning registration can be ignored under the "
        "current provisions."
    )
    result = check_negative_claims(live, passages("ndpa-s-44-01", "gaid-sch-7-para-4-01"))
    assert result.removed == (live,)
    assert result.text == ""


def test_a_power_to_exempt_does_not_support_a_claim() -> None:
    text = "Small businesses are not required to register [NDPA s.44(6)]."
    assert check_negative_claims(text, passages("ndpa-s-44-01")).removed == (text,)


def test_claim_the_cited_provision_itself_makes_is_kept() -> None:
    text = "Faith-based organisations are not required to register [GAID Sch. 7 para. 6(b)]."
    assert check_negative_claims(text, passages("gaid-sch-7-para-6-01")).removed == ()


# --- cautions on unclear provisions ------------------------------------------------------


def test_every_caution_names_a_provision_in_the_corpus() -> None:
    for caution in load_cautions().cautions:
        assert corpus().unit(parse_ref(caution.provision)) is not None, caution.provision


def test_citing_para_4_or_the_fee_schedule_brings_its_caution() -> None:
    assert len(cautions_for(["GAID Sch. 7 para. 4(b)"])) == 1
    assert "reversed" in cautions_for(["GAID Sch. 10"])[0]
    assert cautions_for(["NDPA s.34(1)", "GAID Sch. 7 para. 1(1)(c)"]) == []


def test_ask_the_law_end_to_end_with_the_u09_draft() -> None:
    draft = (
        "GAID Sch. 7 para. 4 lists traders with fewer than fifteen employees as not of major "
        "importance [GAID Sch. 7 para. 4]. Such entities are therefore not subject to the "
        "registration obligations. Registration can be ignored under the current provisions."
    )
    provider = FakeProvider([json.dumps({"answerable": True, "answer": draft})])
    service = AskTheLaw(
        FixedRetriever(),
        ProviderRouter([provider], sleep=lambda _: None),
        corpus(),
        prompt=load_prompt("ask_the_law"),
        prompt_version=prompt_version("ask_the_law"),
    )
    answer = service.ask("I run a small online shop. Do I need to register?")
    assert answer.status is AskStatus.ANSWERED
    assert "ignored" not in answer.answer and "not subject to" not in answer.answer
    assert len(answer.removed_claims) == 2
    assert answer.caution and "professional confirmation" in answer.caution


# Second live run (31 December 2026): two correct sentences about cookies were removed.


def test_the_laws_own_does_not_need_wording_supports_a_claim() -> None:
    # G17. GAID Art. 19(5): necessary cookies "does not need the ticking of a box".
    text = (
        "Article 19 sets out the rules for cookies [GAID Art. 19]. The article defines "
        "necessary cookies and states that these do not require a tick-box."
    )
    checked = check_negative_claims(text, passages("gaid-art-19-01"))
    assert checked.removed == ()


def test_a_sentence_referring_back_is_judged_on_the_sentence_befores_citations() -> None:
    # The same back-reference to a provision that says nothing of the kind is removed.
    text = (
        "Section 40 covers breaches [NDPA s.40]. The section states that small "
        "businesses do not require a breach log."
    )
    checked = check_negative_claims(text, passages("ndpa-s-40-01"))
    assert len(checked.removed) == 1


def test_an_uncited_claim_that_does_not_refer_back_is_still_removed() -> None:
    text = "Section 40 covers breaches [NDPA s.40]. Small firms do not require a breach log."
    assert len(check_negative_claims(text, passages("ndpa-s-40-01")).removed) == 1


def test_where_it_can_be_ignored_is_a_rule_not_a_claim() -> None:
    # G18. GAID Art. 7(l): the notice must not be placed where it can be ignored.
    text = (
        "A banner must be shown [GAID Art. 19(4)]. [GAID Art. 7(l)] further requires "
        "that a cookie notice not be positioned where it can be ignored."
    )
    assert check_negative_claims(text, passages("gaid-art-19-01")).removed == ()
    assert len(check_negative_claims("Late filing can be ignored [GAID Art. 10].", ()).removed)
