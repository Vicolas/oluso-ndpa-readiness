"""Privacy & AI Notice (brief Section 4.2).

This page describes what the app itself does with visitor information. Facts
about the app's behaviour that later milestones implement (redaction, the local
profiler) are worded as commitments the tests will enforce.
"""

from __future__ import annotations

import streamlit as st

from components.layout import page_footer, page_header

info = page_header("Privacy & AI Notice")

st.header("Privacy & AI Notice")
# Keep this note in step with the build: remove it once every AI feature has shipped (M8).
st.caption(
    "Build status: this notice describes the finished app. In the current build the only "
    "AI feature is Ask the Law, which sends your question (after identifiers are removed) "
    "and the matching passages of the law to the AI provider."
)

st.subheader("Use fictional or anonymised information only")
st.markdown(
    "The public demo is for **fictional or anonymised** information. Do not enter real "
    "details about your organisation, your staff or your customers. Real organisations "
    "should use **Private Pilot Mode**, which runs on the organisation's own machine."
)

st.subheader("What is collected")
st.markdown(
    "- Only the answers the readiness assessment needs. These are facts about an "
    "organisation (sector, volumes, systems, practices), not records about individuals.\n"
    "- No names, email addresses, accounts or sign-up.\n"
    "- Answers are held **in your browser session only** and disappear when the session ends."
)

st.subheader("Where your answers go")
st.markdown(
    "To generate results, answers are sent to a **third-party AI provider**: Google (Gemini "
    "API) or, if Google's limit is reached, Groq. **The Gemini free tier may use submitted "
    "content to improve Google's products.** This is why the demo accepts fictional data only."
)
st.markdown(
    "Before any free text is sent to an AI provider, Olùṣọ́ removes common personal "
    "identifiers (email addresses, phone numbers, 11-digit NIN/BVN-like numbers and "
    "card-like numbers) and tells you what was removed."
)

st.subheader("Spreadsheets you upload")
st.markdown(
    "Your records are read by local code only to count and categorise them. "
    "No individual values are sent to the AI or stored."
)

st.subheader("What is not done")
st.markdown(
    "- Nothing you enter is written to disk, logs or analytics.\n"
    '- Logs record events and errors only (for example, "assessment completed"), '
    "never what you typed.\n"
    "- No third-party analytics or trackers."
)

st.subheader("How AI is used and overseen")
st.markdown(
    "Registration and tier decisions are made by fixed rules, not by the AI. The AI "
    "extracts facts from free text, explains gaps and drafts documents. Every output cites "
    "the NDPA or GAID, shows which provider and model produced it, and is a **draft for "
    "review** by a qualified professional or a licensed DPCO."
)

page_footer(info)
