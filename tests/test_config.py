"""Configuration loads, validates, and rejects mistakes."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from pydantic import ValidationError

from oluso import config
from oluso.config import (
    DeadlinesConfig,
    Mode,
    Settings,
    load_deadlines,
    load_default_branding,
    load_limits,
    load_sources,
)


def test_sources_config_loads_with_agreed_values() -> None:
    sources = load_sources()
    assert sources.corpus_as_at == date(2026, 12, 8)
    assert sources.corpus_version == "NDPA-2023 / GAID-2025"
    assert set(sources.documents) == {"ndpa", "gaid"}
    for doc in sources.documents.values():
        assert doc.local_file.startswith("corpus/raw/")
        assert doc.download_url.host == "ndpc.gov.ng"


def test_local_pdf_paths_come_from_config() -> None:
    ndpa = load_sources().documents["ndpa"]
    assert ndpa.local_path() == config.project_root() / ndpa.local_file
    assert ndpa.local_path().name == "Nigeria_Data_Protection_Act_2023.pdf"


def test_limits_match_brief_defaults() -> None:
    limits = load_limits()
    assert limits.session.live_assessments_per_session == 3
    assert limits.session.chat_questions_per_session == 15


def test_car_deadline_values() -> None:
    car = load_deadlines().car_deadline
    assert car.due == date(2027, 3, 31)
    assert car.source == "GAID Art. 7(c)"
    assert car.reference_id == "REF-CAR-DEADLINE"
    assert car.extended_by_notice is None


def test_default_branding_is_oluso() -> None:
    branding = load_default_branding()
    assert branding.firm_name == "Olùṣọ́"
    assert branding.tenant_id is None


@pytest.mark.parametrize("key", ["verifed", "verified"])
def test_unknown_yaml_key_is_rejected(key: str) -> None:
    # "verified" was removed: the deadline's status lives in the reference register.
    car = {"due": "2027-03-31", "source": "x", "reference_id": "REF-X", key: True}
    with pytest.raises(ValidationError, match=key):
        DeadlinesConfig.model_validate({"car_deadline": car})


def test_settings_default_to_demo_mode_without_model_ids(monkeypatch) -> None:
    for var in ("OLUSO_MODE", "GEMINI_MODEL", "GROQ_MODEL", "OLLAMA_MODEL"):
        monkeypatch.delenv(var, raising=False)
    settings = Settings(_env_file=None)  # ignore any local .env
    assert settings.oluso_mode is Mode.DEMO
    assert settings.gemini_model is None


def test_settings_read_environment(monkeypatch) -> None:
    monkeypatch.setenv("OLUSO_MODE", "pilot")
    monkeypatch.setenv("GEMINI_API_KEY", "not-a-real-key")
    settings = Settings(_env_file=None)
    assert settings.oluso_mode is Mode.PILOT
    # Keys are masked if printed or logged.
    assert "not-a-real-key" not in repr(settings)
    assert "not-a-real-key" not in str(settings.gemini_api_key)


def test_invalid_mode_is_rejected(monkeypatch) -> None:
    monkeypatch.setenv("OLUSO_MODE", "production")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_project_root_env_override(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("OLUSO_PROJECT_ROOT", str(tmp_path))
    assert config.project_root() == tmp_path.resolve()
