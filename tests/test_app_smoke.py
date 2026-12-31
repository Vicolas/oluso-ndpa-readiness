"""The Streamlit pages render without errors and always show the disclaimer.

Uses Streamlit's AppTest, which runs a page script headlessly, with no browser.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP_DIR = Path(__file__).resolve().parents[1] / "app"
DISCLAIMER_START = "Olùṣọ́ is a portfolio project. It is not legal advice"

PAGES = [
    APP_DIR / "Home.py",
    APP_DIR / "pages" / "4_Ask_the_Law.py",
    APP_DIR / "pages" / "8_Privacy_and_AI_Notice.py",
]


def all_text(at: AppTest) -> str:
    """Concatenate the text of every element type that can hold the disclaimer."""
    parts = [el.value for el in at.markdown]
    parts += [el.value for el in at.caption]
    parts += [el.value for el in at.warning]
    parts += [el.value for el in at.info]
    return "\n".join(str(p) for p in parts)


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_page_renders_with_disclaimer(page, monkeypatch) -> None:
    monkeypatch.setenv("OLUSO_MODE", "demo")
    at = AppTest.from_file(str(page), default_timeout=30).run()
    assert not at.exception, at.exception
    assert DISCLAIMER_START in all_text(at)
    assert "Corpus as at 8 December 2026" in all_text(at)


def test_home_states_session_limits() -> None:
    at = AppTest.from_file(str(PAGES[0]), default_timeout=30).run()
    text = all_text(at)
    assert "3 live assessments" in text
    assert "15 questions" in text
