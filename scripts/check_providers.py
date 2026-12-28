"""Check that the Gemini and Groq keys in ``.env`` work (``make check-providers``).

Sends one short, fictional question to each provider and prints "OK" or a type
of error. Only the fixed phrases in this file are ever printed: never a key, a
model's answer or a provider's error text, which could repeat part of a request.

Uses the standard library so that it runs before the provider adapters exist.
"""

from __future__ import annotations

import http.client
import json
import re
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from oluso.config import Settings, get_settings

QUESTION = "Reply with one word: what colour is a clear daytime sky?"
TIMEOUT_SECONDS = 30
# Some providers refuse Python's default client name.
HEADERS = {"Content-Type": "application/json", "User-Agent": "provider-check/1.0"}

ERROR_TYPES = {
    400: "request rejected",
    401: "key rejected",
    403: "permission denied",
    404: "model not found",
    413: "request rejected",
    429: "rate limit or quota reached",
}


def post(host: str, path: str, headers: dict[str, str], body: dict) -> tuple[int, bytes]:
    # http.client does not follow redirects, so a key cannot be forwarded to another host.
    connection = http.client.HTTPSConnection(host, timeout=TIMEOUT_SECONDS)
    try:
        connection.request("POST", path, json.dumps(body), {**HEADERS, **headers})
        response = connection.getresponse()
        return response.status, response.read()
    finally:
        connection.close()


def error_type(status: int, body: bytes) -> str:
    # Gemini answers 400, not 401, to an invalid key.
    if status == 400 and b"API_KEY_INVALID" in body:
        return "key rejected (HTTP 400)"
    name = ERROR_TYPES.get(status, "provider unavailable" if status >= 500 else "unexpected reply")
    return f"{name} (HTTP {status})"


def ask_gemini(settings: Settings) -> str:
    key, model = settings.gemini_api_key, settings.gemini_model
    if not key or not key.get_secret_value() or not model:
        return "not configured"
    model = model.removeprefix("models/")
    if not re.fullmatch(r"[\w.\-]+", model):
        return "invalid model name"
    status, body = post(
        "generativelanguage.googleapis.com",
        f"/v1beta/models/{model}:generateContent",
        {"x-goog-api-key": key.get_secret_value()},
        {"contents": [{"parts": [{"text": QUESTION}]}]},
    )
    if status != 200:
        return error_type(status, body)
    parts = json.loads(body)["candidates"][0]["content"]["parts"]
    return "OK" if any(part.get("text") for part in parts) else "empty answer"


def ask_groq(settings: Settings) -> str:
    key, model = settings.groq_api_key, settings.groq_model
    if not key or not key.get_secret_value() or not model:
        return "not configured"
    status, body = post(
        "api.groq.com",
        "/openai/v1/chat/completions",
        {"Authorization": f"Bearer {key.get_secret_value()}"},
        {"model": model, "messages": [{"role": "user", "content": QUESTION}]},
    )
    if status != 200:
        return error_type(status, body)
    answer = json.loads(body)["choices"][0]["message"].get("content")
    return "OK" if answer else "empty answer"


def check(ask: Callable[[Settings], str], settings: Settings) -> str:
    try:
        return ask(settings)
    except TimeoutError:
        return "timed out"
    except (OSError, http.client.HTTPException):
        return "network error"
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        # Includes a key with characters that cannot go in a header: do not show the message.
        return "unreadable reply or badly formed key"


def main() -> int:
    settings = get_settings()
    # Both at once, so a slow provider does not hold up the other.
    with ThreadPoolExecutor() as pool:
        gemini = pool.submit(check, ask_gemini, settings)
        groq = pool.submit(check, ask_groq, settings)
        results = {"Gemini": gemini.result(), "Groq": groq.result()}
    for provider, result in results.items():
        print(f"{provider}: {result}")
    return 0 if set(results.values()) == {"OK"} else 1


if __name__ == "__main__":
    sys.exit(main())
