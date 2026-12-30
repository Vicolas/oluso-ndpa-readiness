"""Ask the Law (brief Module C): grounded questions and answers with checked citations.

Presentation only. ``oluso.services.ask`` does the work; this page draws the
chat, the sources and the "How this was produced" panel. Conversation memory
and a visitor's own key live in this browser session only: the session store
is created inside ``st.session_state``, so it disappears with the session.
"""

from __future__ import annotations

import streamlit as st
from pydantic import SecretStr

from components.layout import page_footer, page_header
from oluso.adapters.session_store import InMemorySessionStore
from oluso.config import Mode
from oluso.core.qa.ask import AskAnswer, AskStatus
from oluso.services.ask import AskOutcome, AskService
from oluso.services.llm import OwnKey

SESSION = "this-session"  # one store per browser session, so a fixed id is enough

info = page_header("Ask the Law")

if "ask_store" not in st.session_state:
    st.session_state.ask_store = InMemorySessionStore()
    st.session_state.ask_log = []  # (question shown, AskOutcome) pairs for display
service = AskService(st.session_state.ask_store)

st.header("Ask the Law")
st.markdown(
    "Ask a question about the **Nigeria Data Protection Act 2023** or the **GAID 2025**. "
    "Olùṣọ́ answers only from the official text, cites the section or article behind each "
    "statement, and shows you the passages so you can check them. If the law it holds does "
    "not answer your question, it says so. Answers are drafts for review, not legal advice."
)

own_key: OwnKey | None = None
if info.mode is Mode.PILOT:
    st.caption(
        "AI provider: the local model on this machine. Nothing leaves the computer unless "
        "the operator has enabled a hosted provider."
    )
else:
    with st.sidebar.expander("Use your own API key (optional)"):
        st.caption(
            "Held in this browser session only. Never logged or stored. "
            "Questions asked with your own key do not count towards the session limit."
        )
        provider = st.selectbox("Provider", ["Gemini", "Groq"], key="own_provider")
        key = st.text_input("API key", type="password", key="own_key")
        if key.strip():
            own_key = OwnKey(provider=provider.lower(), api_key=SecretStr(key.strip()))

left = service.questions_left(SESSION, own_key)
if left is not None:
    st.caption(f"Questions left in this session: **{left}** of {service.limit}.")


def _escape(text: str) -> str:
    # Streamlit reads "$...$" as LaTeX; legal text should never turn into maths.
    return text.replace("$", "\\$")


def show_answer(answer: AskAnswer) -> None:
    if answer.status is AskStatus.ANSWERED:
        st.markdown(_escape(answer.answer))
    elif answer.status is AskStatus.NOT_IN_CORPUS:
        st.info(answer.answer)
    else:
        st.warning(answer.answer)
    if answer.caution:
        st.info(answer.caution)
    if answer.removed_statements:
        count = len(answer.removed_statements)
        st.caption(
            f"Figures check: {count} statement{'s were' if count > 1 else ' was'} removed because "
            "its figures were not in the law it cited."
        )
    if answer.removed_claims:
        count = len(answer.removed_claims)
        st.caption(
            f"Claims check: {count} statement{'s were' if count > 1 else ' was'} removed because "
            "it said the law does not require something, and the passages it cited do not say so."
        )
    if answer.redaction.changed:
        st.caption(answer.redaction.summary())
    if answer.flagged:
        st.caption(
            "Citation check: "
            + "; ".join(f"[{c.written}] {c.status}: {c.reason}" for c in answer.flagged)
        )
    if answer.sources:
        with st.expander(f"Sources ({len(answer.sources)} passages retrieved)"):
            for source in answer.sources:
                pages = (
                    f"page {source.page}"
                    if source.page == source.page_end
                    else f"pages {source.page}-{source.page_end}"
                )
                tag = " · cited" if source.cited else ""
                st.markdown(f"**{source.ref}** {source.title or ''} ({pages}){tag}")
                st.text(source.text)
            st.caption("Verify against the official text on the NDPC website.")
    with st.expander("How this was produced"):
        if answer.provider:
            left_machine = "yes" if answer.data_left_machine else "no"
            st.markdown(
                f"- Provider and model: **{answer.provider}**, `{answer.model}`\n"
                f"- Your question left this computer: **{left_machine}**\n"
                f"- Prompt version: {answer.prompt_version}\n"
                f"- Citations shown: {len(answer.citations)}; adjusted or removed by the "
                f"citation check: {len(answer.flagged)}"
            )
        else:
            st.markdown("- No AI model was called: retrieval found no passages to answer from.")
        if answer.search_queries:
            st.markdown(
                "- Searched with your question and, in the law's own words: "
                + "; ".join(f"*{q}*" for q in answer.search_queries)
            )
        st.markdown(
            "- Passages come from hybrid search (keyword + meaning) over the NDPA 2023 and "
            "GAID 2025. Every citation is checked against the corpus and the retrieved passages, "
            "and every figure against the law it cites."
        )


def show_outcome(outcome: AskOutcome) -> None:
    if outcome.answer is not None:
        show_answer(outcome.answer)
    else:
        st.warning(outcome.message)


for asked, outcome in st.session_state.ask_log:
    with st.chat_message("user"):
        st.markdown(_escape(asked))
    with st.chat_message("assistant"):
        show_outcome(outcome)

question = st.chat_input("Ask about the NDPA or GAID")
if question:
    with st.chat_message("user"):
        st.markdown(_escape(question))
    with st.chat_message("assistant"), st.spinner("Searching the law and checking citations..."):
        outcome = service.ask(SESSION, question, own_key)
        show_outcome(outcome)
    # Show the redacted wording in the log, so identifiers do not linger on screen either.
    shown = outcome.answer.question if outcome.answer is not None else question
    st.session_state.ask_log.append((shown, outcome))

if st.session_state.ask_log and st.button("Clear conversation"):
    service.clear_history(SESSION)
    st.session_state.ask_log = []
    st.rerun()

page_footer(info)
