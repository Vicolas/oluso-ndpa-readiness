"""Parsing and formatting legal references."""

from __future__ import annotations

import pytest

from oluso.core.citations.refs import InvalidReferenceError, LegalRef, parse_ref


@pytest.mark.parametrize(
    ("text", "instrument", "unit", "path"),
    [
        ("NDPA s.32", "NDPA", "s.32", ()),
        ("NDPA s.3(1)", "NDPA", "s.3", ("1",)),
        ("ndpa s 65", "NDPA", "s.65", ()),
        ("NDPA Sch.", "NDPA", "Sch.", ()),
        ("GAID Art. 7(c)", "GAID", "Art. 7", ("c",)),
        ("GAID Art. 10(14)", "GAID", "Art. 10", ("14",)),
        ("GAID Article 10 (14)", "GAID", "Art. 10", ("14",)),
        ("GAID Art.08(3)(i)", "GAID", "Art. 8", ("3", "i")),
        ("GAID Sch. 10", "GAID", "Sch. 10", ()),
        ("GAID Schedule 7 paragraph 1(1)(c)", "GAID", "Sch. 7 para. 1", ("1", "c")),
        ("GAID Sch. 7 para. 2(4)", "GAID", "Sch. 7 para. 2", ("4",)),
        ("GAID Title", "GAID", "Title", ()),
        ("GAID Preamble", "GAID", "Preamble", ()),
        ("GAID Closing", "GAID", "Closing", ()),
    ],
)
def test_parse(text: str, instrument: str, unit: str, path: tuple[str, ...]) -> None:
    ref = parse_ref(text)
    assert (ref.instrument, ref.unit, ref.path) == (instrument, unit, path)


@pytest.mark.parametrize(
    ("text", "canonical"),
    [
        ("GAID Article 10 (14)", "GAID Art. 10(14)"),
        ("ndpa s 3(1)", "NDPA s.3(1)"),
        ("GAID schedule 7 para 1(1)(c)", "GAID Sch. 7 para. 1(1)(c)"),
    ],
)
def test_formats_back_to_canonical_form(text: str, canonical: str) -> None:
    assert str(parse_ref(text)) == canonical


def test_round_trip() -> None:
    ref = LegalRef(instrument="GAID", unit="Sch. 7 para. 3", path=("1", "a"))
    assert parse_ref(str(ref)) == ref


@pytest.mark.parametrize(
    "text",
    [
        "GDPR Art. 6",  # not in the corpus
        "NDPA Art. 5",  # the NDPA has sections
        "GAID s.10",  # the GAID has articles
        "GAID Sch.",  # GAID schedules are numbered
        "NDPA Preamble",
        "GAID Art. ten",
        "Art. 10",  # no instrument
        "",
    ],
)
def test_rejects_invalid(text: str) -> None:
    with pytest.raises(InvalidReferenceError):
        parse_ref(text)
