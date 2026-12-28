"""The live provider check reports only fixed phrases. No test here uses the network."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from oluso.config import Settings

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_providers.py"
spec = importlib.util.spec_from_file_location("check_providers", SCRIPT)
assert spec and spec.loader
check_providers = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_providers)

FAKE_KEY = "fake-key-for-tests"
SETTINGS = Settings(
    _env_file=None,
    gemini_api_key=FAKE_KEY,
    gemini_model="gemini-test",
    groq_api_key=FAKE_KEY,
    groq_model="groq-test",
)
GEMINI_OK = {"candidates": [{"content": {"parts": [{"text": "Blue"}]}}]}
GROQ_OK = {"choices": [{"message": {"content": "Blue"}}]}


def run(monkeypatch, capsys, reply, settings: Settings = SETTINGS) -> tuple[int, str]:
    def post(host, path, headers, body):
        assert FAKE_KEY not in path, "a key in the address could end up in a log"
        return reply(host)

    monkeypatch.setattr(check_providers, "post", post)
    monkeypatch.setattr(check_providers, "get_settings", lambda: settings)
    code = check_providers.main()
    captured = capsys.readouterr()
    assert FAKE_KEY not in captured.out + captured.err
    return code, captured.out


def test_both_ok_and_the_answer_is_not_printed(monkeypatch, capsys) -> None:
    def reply(host):
        return 200, json.dumps(GROQ_OK if "groq" in host else GEMINI_OK).encode()

    assert run(monkeypatch, capsys, reply) == (0, "Gemini: OK\nGroq: OK\n")


@pytest.mark.parametrize(
    ("status", "body", "expected"),
    [
        (400, b'{"reason": "API_KEY_INVALID"}', "key rejected (HTTP 400)"),
        (401, b"", "key rejected (HTTP 401)"),
        (404, b"", "model not found (HTTP 404)"),
        (429, b"", "rate limit or quota reached (HTTP 429)"),
        (503, b"", "provider unavailable (HTTP 503)"),
        (200, b"not json", "unreadable reply or badly formed key"),
    ],
)
def test_errors_are_named_without_the_reply(monkeypatch, capsys, status, body, expected) -> None:
    def reply(host):
        return status, body + FAKE_KEY.encode()  # a provider echoing the key back

    code, out = run(monkeypatch, capsys, reply)
    assert code == 1
    assert out == f"Gemini: {expected}\nGroq: {expected}\n"


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (TimeoutError(FAKE_KEY), "timed out"),
        (OSError(FAKE_KEY), "network error"),
        (ValueError(FAKE_KEY), "unreadable reply or badly formed key"),
    ],
)
def test_exceptions_are_named_without_their_message(monkeypatch, capsys, error, expected) -> None:
    def reply(host):
        raise error

    assert run(monkeypatch, capsys, reply) == (1, f"Gemini: {expected}\nGroq: {expected}\n")


def test_missing_settings_send_nothing(monkeypatch, capsys) -> None:
    def reply(host):
        raise AssertionError("nothing should be sent")

    code, out = run(
        monkeypatch,
        capsys,
        reply,
        Settings(
            _env_file=None,
            gemini_api_key=None,
            gemini_model=None,
            groq_api_key=None,
            groq_model=None,
        ),
    )
    assert (code, out) == (1, "Gemini: not configured\nGroq: not configured\n")
