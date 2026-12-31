"""Read a model's JSON reply into a Pydantic model.

Models often wrap JSON in a Markdown code fence or add a sentence before it,
so the parser takes the outermost ``{...}`` before validating. Anything that
still fails validation is the caller's cue for one repair attempt.
"""

from __future__ import annotations

import json

from pydantic import BaseModel, ValidationError


class ParseFailureError(ValueError):
    """The text is not valid JSON for the schema. ``reason`` is short and safe to send back."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def parse_json[T: BaseModel](text: str, schema: type[T]) -> T:
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end < start:
        raise ParseFailureError("no JSON object found")
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise ParseFailureError(f"invalid JSON: {exc.msg}") from None
    try:
        return schema.model_validate(data)
    except ValidationError as exc:
        fields = ", ".join(".".join(str(p) for p in e["loc"]) or "root" for e in exc.errors())
        raise ParseFailureError(f"JSON does not match the schema (fields: {fields})") from None


def schema_instruction(schema: type[BaseModel]) -> str:
    """The sentence appended to a prompt that asks for JSON matching ``schema``."""
    return (
        "Reply with a single JSON object only, no other text, matching this JSON Schema:\n"
        + json.dumps(schema.model_json_schema(), separators=(",", ":"))
    )
