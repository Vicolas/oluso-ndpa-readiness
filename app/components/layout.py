"""Shared page header and footer.

Every page calls ``page_header`` first and ``page_footer`` last, so the
disclaimer and author links are never missing from a page (brief Section 4.1).
"""

from __future__ import annotations

import streamlit as st

from oluso.config import Mode
from oluso.services.site import SiteInfo, get_site_info


def page_header(page_title: str) -> SiteInfo:
    """Configure the page, draw the brand header and return the site info for the page body."""
    info = get_site_info()
    st.set_page_config(page_title=f"{page_title} · {info.branding.firm_name}", layout="wide")

    st.title(info.branding.firm_name)
    st.caption(info.branding.tagline)

    # The mode is stated in words, not colour alone, for accessibility.
    if info.mode is Mode.PILOT:
        st.warning(
            "**Private Pilot Mode.** This session runs locally. "
            "Hosted AI providers are disabled unless the operator has enabled one."
        )
    else:
        st.info(
            "**Public demo.** Enter fictional or anonymised information only. "
            "See the Privacy & AI Notice."
        )
    return info


def page_footer(info: SiteInfo) -> None:
    """Disclaimer, corpus date, author and repository links."""
    st.divider()
    st.caption(f"**Disclaimer.** {info.disclaimer}")
    st.caption(
        f"Corpus as at {info.corpus_as_at_display} · "
        f"Built by {info.author_name} · "
        f"[LinkedIn]({info.author_linkedin}) · "
        f"[GitHub]({info.author_github}) · "
        f"[Source code]({info.repo_url})"
    )
