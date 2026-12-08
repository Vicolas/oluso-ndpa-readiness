"""Site-wide information for any front end (Streamlit now, a web app or API later).

The UI calls these functions and only renders the result. Keeping even simple
lookups here means a second front end gets identical wording and behaviour for
free.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from oluso.config import Mode, get_settings, load_default_branding, load_limits, load_sources
from oluso.core.disclaimer import DRAFT_MARKER, disclaimer_text, format_corpus_date
from oluso.core.models import Branding

AUTHOR_NAME = "Victory Odianosen"
AUTHOR_LINKEDIN = "https://www.linkedin.com/in/victory-agbonighale/"
AUTHOR_GITHUB = "https://github.com/Vicolas"
REPO_URL = "https://github.com/Vicolas/oluso-ndpa-readiness"


@dataclass(frozen=True)
class SiteInfo:
    """Everything the page header, footer and notices need."""

    branding: Branding
    disclaimer: str
    draft_marker: str
    corpus_as_at: date
    corpus_as_at_display: str
    mode: Mode
    live_assessments_per_session: int
    chat_questions_per_session: int
    author_name: str = AUTHOR_NAME
    author_linkedin: str = AUTHOR_LINKEDIN
    author_github: str = AUTHOR_GITHUB
    repo_url: str = REPO_URL


def get_site_info(branding: Branding | None = None) -> SiteInfo:
    """Build the site information, using session branding if the UI passes one."""
    sources = load_sources()
    limits = load_limits()
    active_branding = branding or load_default_branding()
    return SiteInfo(
        branding=active_branding,
        disclaimer=disclaimer_text(sources.corpus_as_at, active_branding),
        draft_marker=DRAFT_MARKER,
        corpus_as_at=sources.corpus_as_at,
        corpus_as_at_display=format_corpus_date(sources.corpus_as_at),
        mode=get_settings().oluso_mode,
        live_assessments_per_session=limits.session.live_assessments_per_session,
        chat_questions_per_session=limits.session.chat_questions_per_session,
    )
