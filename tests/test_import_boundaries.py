"""Enforce the ports-and-adapters rule: core/ stays independent of the outside world.

core/ may import the standard library, Pydantic, PyYAML, Jinja2, LangGraph and
other core modules. It must never import a UI framework, an LLM SDK, a storage
or cloud library, or the outer layers of this package. See docs/adr/0001.

How it works: parse every Python file under core/ with ``ast`` (without running
it) and collect the top-level name of each import. ``ast`` is used rather than
importing the modules, so a forbidden import is caught even inside a function
or a branch that never runs.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

CORE_DIR = Path(__file__).resolve().parents[1] / "src" / "oluso" / "core"

# Matched against the full dotted module name and every prefix of it.
FORBIDDEN = {
    # UI and web frameworks
    "streamlit",
    "fastapi",
    "starlette",
    # Agent orchestration: the graph is wired in services/agent.py; core keeps the steps
    "langgraph",
    "langchain_core",
    # LLM SDKs
    "google.genai",
    "google.generativeai",
    "groq",
    "ollama",
    "openai",
    # Storage, cloud and HTTP clients
    "boto3",
    "botocore",
    "sqlalchemy",
    "lancedb",
    "psycopg",
    "psycopg2",
    "redis",
    "requests",
    "httpx",
    # PDF parsing is offline tooling (oluso.corpus), never domain logic
    "pdfplumber",
    "pdfminer",
    "oluso.corpus",
    # Retrieval maths and models are adapters; core/retrieval stays pure Python
    "numpy",
    "fastembed",
    "onnxruntime",
    "rank_bm25",
    # Outer layers of this package
    "oluso.adapters",
    "oluso.services",
    "oluso.config",
}


def imported_modules(source: str) -> set[str]:
    """Return every module name imported by ``source``."""
    modules: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            modules.add(node.module)
            # `from google import genai` imports google.genai.
            modules.update(f"{node.module}.{alias.name}" for alias in node.names)
    return modules


def violations(source: str) -> set[str]:
    """Return the forbidden modules imported by ``source``."""
    found = set()
    for module in imported_modules(source):
        parts = module.split(".")
        prefixes = {".".join(parts[: i + 1]) for i in range(len(parts))}
        if prefixes & FORBIDDEN:
            found.add(module)
    return found


CORE_FILES = sorted(CORE_DIR.rglob("*.py"))


def test_core_has_python_files() -> None:
    # Guards against the path being wrong, which would make the next test pass vacuously.
    assert CORE_FILES, f"no Python files found under {CORE_DIR}"


@pytest.mark.parametrize("path", CORE_FILES, ids=lambda p: str(p.relative_to(CORE_DIR)))
def test_core_file_has_no_forbidden_imports(path: Path) -> None:
    bad = violations(path.read_text(encoding="utf-8"))
    assert not bad, f"{path} imports {sorted(bad)}; core/ must use a port instead"


@pytest.mark.parametrize(
    "source",
    [
        "import streamlit as st",
        "from google import genai",
        "import google.genai",
        "from groq import Groq",
        "from oluso.adapters.clock import SystemClock",
        "def f():\n    import boto3",
    ],
)
def test_checker_catches_planted_violations(source: str) -> None:
    """Prove the checker works: each planted import must be reported."""
    assert violations(source)


@pytest.mark.parametrize(
    "source",
    [
        "from pydantic import BaseModel",
        "from oluso.core.models import Branding",
        "import yaml",
        "from google.protobuf import message",  # google.* is fine; google.genai is not
        "from . import models",
    ],
)
def test_checker_allows_permitted_imports(source: str) -> None:
    assert not violations(source)
