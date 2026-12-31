"""``make eval-ask`` writes results and its docs section; run here with a fake provider."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

from oluso.adapters.llm.fake import FakeProvider
from oluso.adapters.session_store import InMemorySessionStore
from oluso.config import Settings
from oluso.core.llm.router import ProviderRouter
from oluso.services.ask import AskService

ROOT = Path(__file__).resolve().parents[1]


def load_script():
    spec = importlib.util.spec_from_file_location("eval_ask", ROOT / "scripts" / "eval_ask.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class AllUnits:
    """Retrieves the same S.24 chunk for every question."""

    def retrieve(self, query, k=5, filters=None):
        from oluso.adapters.corpus_files import load_chunks
        from oluso.config import load_sources

        return [
            c for c in load_chunks(load_sources().processed_path()) if c.chunk_id == "ndpa-s-24-01"
        ]


def fake_service(_store) -> AskService:
    def reply(messages):
        question = messages[-1].content
        out_of_scope = "GDPR" in question or "tax" in question.lower()
        if out_of_scope:
            return json.dumps({"answerable": False, "answer": ""})
        return json.dumps({"answerable": True, "answer": "Processing must be fair [NDPA s.24]."})

    return AskService(
        InMemorySessionStore(),
        settings=Settings(_env_file=None),
        retriever=AllUnits,
        router=lambda _key: ProviderRouter([FakeProvider(reply)]),
    )


def test_eval_ask_writes_results_and_docs(tmp_path, monkeypatch) -> None:
    script = load_script()
    doc = tmp_path / "evaluation.md"
    doc.write_text(f"intro\n{script.BEGIN}\nold\n{script.END}\noutro\n", encoding="utf-8")
    monkeypatch.setattr(script, "RESULTS", tmp_path / "ask_latest.json")
    monkeypatch.setattr(script, "DOC", doc)
    monkeypatch.setattr(script, "AskService", fake_service)
    script.main()

    results = json.loads((tmp_path / "ask_latest.json").read_text(encoding="utf-8"))
    assert results["answer_key_status"] == "provisional: answer key not yet human-reviewed"
    assert results["providers"] == ["fake fake-model"]
    assert len(results["out_of_scope"]) == 11
    assert len(results["in_scope"]) == 47  # 28 held-out test + 19 owner's questions
    assert results["summary_written_after_the_fixes"]["questions"] == 10
    assert 0 <= results["summary"]["out_of_scope_refused"] <= 1
    text = doc.read_text(encoding="utf-8")
    assert text.startswith("intro\n") and text.endswith("outro\n") and "old" not in text
    assert "| Out-of-scope questions declined (11) |" in text


def test_docs_have_the_ask_block() -> None:
    script = load_script()
    text = (ROOT / "docs" / "evaluation.md").read_text(encoding="utf-8")
    assert script.BEGIN in text and script.END in text


def test_provider_errors_are_not_counted_as_declined(tmp_path, monkeypatch) -> None:
    from oluso.core.llm.errors import ProviderUnavailableError

    script = load_script()
    doc = tmp_path / "evaluation.md"
    doc.write_text(f"{script.BEGIN}\n{script.END}\n", encoding="utf-8")
    monkeypatch.setattr(script, "RESULTS", tmp_path / "ask_latest.json")
    monkeypatch.setattr(script, "DOC", doc)

    def failing(_store) -> AskService:
        return AskService(
            InMemorySessionStore(),
            settings=Settings(_env_file=None),
            retriever=AllUnits,
            router=lambda _key: ProviderRouter([FakeProvider([ProviderUnavailableError("x")])]),
        )

    monkeypatch.setattr(script, "AskService", failing)
    script.main()
    summary = json.loads((tmp_path / "ask_latest.json").read_text(encoding="utf-8"))["summary"]
    assert summary["out_of_scope_refused"] == 0
    assert summary["errors"] == 58
