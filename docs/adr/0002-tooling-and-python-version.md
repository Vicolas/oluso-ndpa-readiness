# ADR 0002 — Python version, dependency pinning and quality tooling

- **Status:** Accepted (M0)
- **Date:** 2026-12-08

## Context
The app must run on a developer Mac, in GitHub Actions and on Streamlit Community Cloud, at zero
cost. The developer machine's default `python3` is 3.15, which is newer than some planned
dependencies (`onnxruntime` for `fastembed`, `pyarrow`) reliably publish wheels for.

## Decision
- **Python 3.12** everywhere (`requires-python = ">=3.12,<3.13"`, `.venv` built with
  `python3.12`, CI `setup-python 3.12`, Streamlit Cloud set to 3.12 at deploy time).
- **Dependencies pinned by hand** in `requirements.txt` (runtime; Streamlit Cloud installs it)
  and `requirements-dev.txt` (adds test/lint tools). `pyproject.toml` holds package metadata and
  tool settings with loose lower bounds. `requirements.txt` ends with `.` to install the `oluso`
  package from `src/`.
- **Ruff** for lint and formatting (one fast tool, replaces flake8/isort/black), with the
  bandit-derived `S` rules for basic security checks.
- **detect-secrets** (pip-installable) as the secrets scanner, run with the same baseline in the
  pre-commit hook, in `make lint`, and in CI.
- **pre-commit** for ruff, ruff-format, detect-secrets and basic file checks.

## Alternatives considered
- **Python 3.11 / 3.13.** 3.11 works but is older; 3.13 is newer than some ML wheels at times.
- **`uv` or `pip-tools`** for lock files. Better at scale; not installed, and hand pins are
  readable for a project this size. Revisit if pins drift.
- **gitleaks.** Excellent, but a Go binary needing separate install in each environment.

## Consequences
- One interpreter version to reason about; fewer install surprises on Streamlit Cloud.
- Pins must be bumped manually; a dependency added in a milestone is pinned in that milestone.
- Installing from `.` on Streamlit Cloud is verified in M12 (deploy).
