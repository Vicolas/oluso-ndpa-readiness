"""Home page of the Olùṣọ́ Streamlit app.

Run with ``make run``. This file only arranges text and widgets: all content
that could change (branding, disclaimer, limits) comes from the service layer.
"""

from __future__ import annotations

import streamlit as st

from components.layout import page_footer, page_header

info = page_header("Home")

st.header("Know where your organisation stands under Nigeria's data protection law")
st.markdown(
    "Nigerian organisations must comply with the **Nigeria Data Protection Act 2023 (NDPA)** "
    "and the NDPC's **General Application and Implementation Directive 2025 (GAID)**. "
    f"**{info.branding.firm_name}** helps an organisation prepare *before* a licensed Data "
    "Protection Compliance Organisation (DPCO) audits it: a readiness self-assessment, a gap "
    "analysis with cited sources, and drafts of the documents a DPCO will ask for."
)

st.subheader("Meet Olùṣọ́")
st.markdown(
    "*Olùṣọ́* is Yoruba for *watchman* or *guardian*. Olùṣọ́ is a calm, precise "
    "readiness guide. It explains in plain English, cites the NDPA section or GAID article "
    "behind every statement, and says when something needs a professional. "
    "Olùṣọ́ is not a lawyer, an auditor or a DPCO."
)

st.subheader("Start here")
st.page_link(
    "pages/4_Ask_the_Law.py", label="Ask the Law: questions answered from the NDPA and GAID"
)
st.page_link("pages/8_Privacy_and_AI_Notice.py", label="Read the Privacy & AI Notice")
st.markdown(
    "Coming in later milestones: sample assessments, a live readiness check, "
    "the Learning Hub and Library, and a partner preview."
)

st.subheader("Before you try the demo")
st.markdown(
    "- This demo runs on **free tiers**, with usage limits shared by all visitors. "
    f"Each session can run **{info.live_assessments_per_session} live assessments** and "
    f"**{info.chat_questions_per_session} questions**.\n"
    "- When limits are reached, Olùṣọ́ switches provider or shows a friendly message. "
    "Sample assessments always work because they are pre-computed.\n"
    "- The app may be asleep and take a short while to wake up.\n"
    "- **Enter fictional data only.** Free-tier AI providers may use submitted content to "
    "improve their products. Real organisations should use Private Pilot Mode."
)

with st.expander("What this project demonstrates (for technical visitors)"):
    st.markdown(
        "- **Ports-and-adapters architecture:** the domain core never imports the UI, an LLM SDK "
        "or a storage library, and a test enforces this.\n"
        "- **Rules where the law gives rules:** registration and tiering are deterministic code, "
        "not LLM judgement.\n"
        "- **Grounded answers:** hybrid retrieval (BM25 + dense) over the NDPA and GAID, with "
        "every citation validated against the corpus.\n"
        "- **Measured quality:** evaluation suites for retrieval, classification, gap detection, "
        "citations and privacy guards.\n"
        "- **Privacy by design:** no storage of visitor input, PII redaction, and a local data "
        "profiler so spreadsheet values never reach the AI."
    )

st.warning(f"**Disclaimer.** {info.disclaimer}")

page_footer(info)
