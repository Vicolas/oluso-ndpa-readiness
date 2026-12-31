"""Configuration loading.

Two kinds of configuration, kept separate on purpose:

1. **Environment settings** (``Settings``): things that differ per machine or
   deployment, and secrets. Read from environment variables and, locally, from
   ``.env``. API keys are ``SecretStr`` so they print as ``**********`` if a
   settings object is ever logged by mistake.

2. **Project configuration** (``config/*.yaml``): versioned, reviewed data that
   is the same everywhere: official source URLs, local PDF filenames, session
   limits, default branding, filing deadlines. Each file is validated into a
   Pydantic model when loaded, so a typo fails immediately with a clear error
   instead of surfacing later as a wrong answer.

This module sits outside ``core/`` because it touches the file system and the
environment. Core code receives already-loaded values; it never reads config
itself.
"""

from __future__ import annotations

import os
from datetime import date
from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from oluso.core.models import Branding

# --------------------------------------------------------------------------- #
# Locating the repository
# --------------------------------------------------------------------------- #


def project_root() -> Path:
    """Return the repository root.

    Order of precedence:
    1. ``OLUSO_PROJECT_ROOT``, for unusual deployments.
    2. Three levels above this file (src/oluso/config.py), which is right for
       an editable install and for running from a checkout.
    3. The current working directory. Streamlit Community Cloud runs from the
       repository root, so this covers a non-editable install there.
    """
    if env_root := os.environ.get("OLUSO_PROJECT_ROOT"):
        return Path(env_root).resolve()
    candidate = Path(__file__).resolve().parents[2]
    if (candidate / "config").is_dir():
        return candidate
    return Path.cwd()


def config_dir() -> Path:
    return project_root() / "config"


# --------------------------------------------------------------------------- #
# Environment settings
# --------------------------------------------------------------------------- #


class Mode(StrEnum):
    """``demo``: public, fictional data only. ``pilot``: local run for a real business."""

    DEMO = "demo"
    PILOT = "pilot"


class Settings(BaseSettings):
    """Per-deployment settings from environment variables (and ``.env`` locally).

    Model IDs have no defaults: free-tier model names change, and the brief
    forbids hard-coding them. Code that needs a model must handle ``None``.
    """

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    oluso_mode: Mode = Mode.DEMO

    gemini_api_key: SecretStr | None = None
    gemini_model: str | None = None
    groq_api_key: SecretStr | None = None
    groq_model: str | None = None
    ollama_host: str = "http://localhost:11434"
    ollama_model: str | None = None

    # Pilot Mode uses the local Ollama model only. An operator may add ONE hosted
    # provider, and should do so only with a key whose terms exclude training on
    # submitted data (brief Section 4.5). Unset means nothing leaves the machine.
    oluso_pilot_hosted_provider: Literal["gemini", "groq"] | None = None
    # Disk cache of LLM replies, for development and evaluation runs only. Never
    # switch it on for the public demo: cached prompts can hold what visitors typed.
    oluso_llm_cache: bool = False


# --------------------------------------------------------------------------- #
# YAML project configuration
# --------------------------------------------------------------------------- #


class _Strict(BaseModel):
    # Reject unknown keys so a misspelt field in YAML is an error, not ignored.
    model_config = ConfigDict(extra="forbid", frozen=True)


class SourceDocument(_Strict):
    title: str
    short_name: Literal["NDPA", "GAID"]
    reference: str | None = None
    issued: date | None = None
    # Path relative to the project root. The PDF is git-ignored and never re-hosted.
    local_file: str
    official_page_url: HttpUrl
    download_url: HttpUrl

    def local_path(self) -> Path:
        return project_root() / self.local_file


class SourcesConfig(_Strict):
    corpus_as_at: date
    corpus_version: str
    processed_dir: str
    documents: dict[str, SourceDocument]
    # NDPC's list of licensed DPCOs. Linked, never copied (brief Section 6.8).
    dpco_list_url: HttpUrl | None = None

    def processed_path(self) -> Path:
        return project_root() / self.processed_dir


class SessionLimits(_Strict):
    live_assessments_per_session: int = Field(ge=0)
    chat_questions_per_session: int = Field(ge=0)


class UploadLimits(_Strict):
    max_file_mb: float = Field(gt=0)
    max_rows: int = Field(gt=0)


class LimitsConfig(_Strict):
    session: SessionLimits
    upload: UploadLimits


class Deadline(_Strict):
    due: date
    source: str
    # Id in src/oluso/core/knowledge/regulatory_references.yaml. The deadline is
    # confirmed only when that entry is usable (test_passed and human_reviewed);
    # the status lives in the register alone, so it cannot drift out of step.
    reference_id: str
    # Set only when an NDPC notice in the corpus extends the deadline.
    extended_by_notice: str | None = None


class DeadlinesConfig(_Strict):
    car_deadline: Deadline


class RetrievalConfig(_Strict):
    embedding_model: str
    model_cache_dir: str
    query_prefix: str
    index_dir: str
    candidates: int = Field(ge=5)
    rrf_k: int = Field(ge=1)
    reference_boost: bool
    max_per_provision: int | None = Field(ge=1)
    template_units: tuple[str, ...]
    template_weight: float = Field(gt=0, le=1)
    topic_map: bool = False

    def model_cache_path(self) -> Path:
        return project_root() / self.model_cache_dir

    def index_path(self) -> Path:
        return project_root() / self.index_dir


class GenerationConfig(_Strict):
    temperature: float = Field(ge=0, le=2)
    max_output_tokens: int = Field(ge=64)
    timeout_seconds: float = Field(gt=0)
    ollama_timeout_seconds: float = Field(gt=0)
    ollama_context_tokens: int = Field(ge=2048)


class RetryConfig(_Strict):
    max_retries: int = Field(ge=0)
    backoff_seconds: float = Field(ge=0)
    max_wait_seconds: float = Field(ge=0)


class AskTheLawConfig(_Strict):
    rewrite_queries: bool
    retrieval_k: int = Field(ge=1, le=12)
    pilot_retrieval_k: int = Field(default=6, ge=1, le=12)
    search_depth: int = Field(default=20, ge=1, le=50)
    link_passages: int = Field(default=0, ge=0, le=6)
    history_turns: int = Field(ge=0)
    max_question_chars: int = Field(ge=50)


class LLMConfig(_Strict):
    generation: GenerationConfig
    retries: RetryConfig
    ask_the_law: AskTheLawConfig
    cache_dir: str

    def cache_path(self) -> Path:
        return project_root() / self.cache_dir


def _read_yaml(name: str) -> dict:
    path = config_dir() / name
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)  # safe_load: never construct arbitrary objects
    if not isinstance(data, dict):
        raise ValueError(f"{path} must contain a YAML mapping at the top level")
    return data


@lru_cache
def load_sources() -> SourcesConfig:
    return SourcesConfig.model_validate(_read_yaml("sources.yaml"))


@lru_cache
def load_limits() -> LimitsConfig:
    return LimitsConfig.model_validate(_read_yaml("limits.yaml"))


@lru_cache
def load_deadlines() -> DeadlinesConfig:
    return DeadlinesConfig.model_validate(_read_yaml("deadlines.yaml"))


@lru_cache
def load_retrieval() -> RetrievalConfig:
    return RetrievalConfig.model_validate(_read_yaml("retrieval.yaml"))


@lru_cache
def load_llm() -> LLMConfig:
    return LLMConfig.model_validate(_read_yaml("llm.yaml"))


@lru_cache
def load_default_branding() -> Branding:
    return Branding.model_validate(_read_yaml("branding.yaml"))


@lru_cache
def get_settings() -> Settings:
    return Settings()
