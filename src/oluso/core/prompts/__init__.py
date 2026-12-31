"""Versioned prompt files, each with a header comment stating its purpose.

A prompt file is Markdown. It starts with an HTML comment holding the prompt's
name, version and purpose; that header is for maintainers and is stripped
before the text is sent to a model. Changing a prompt's wording means bumping
its version, so evaluation results can say which prompt produced them.
"""

from __future__ import annotations

import re
from importlib.resources import files

_HEADER = re.compile(r"\A\s*<!--(.*?)-->\s*", re.DOTALL)


def load_prompt(name: str) -> str:
    """The text of ``core/prompts/<name>.md`` without its header comment."""
    text = files(__package__).joinpath(f"{name}.md").read_text(encoding="utf-8")
    return _HEADER.sub("", text, count=1).strip()


def prompt_version(name: str) -> str:
    """The ``Version:`` line of a prompt's header, e.g. ``"1 (2026-12-28)"``."""
    text = files(__package__).joinpath(f"{name}.md").read_text(encoding="utf-8")
    header = _HEADER.match(text)
    found = re.search(r"^\s*Version:\s*(.+)$", header.group(1), re.M) if header else None
    if found is None:
        raise ValueError(f"prompt {name!r} has no Version line in its header")
    return found.group(1).strip()
