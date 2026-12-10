# Common tasks. Run `make help` to list them.
# All commands use the project virtual environment in .venv (Python 3.12).

PYTHON_BOOTSTRAP ?= python3.12
VENV := .venv
PY := $(VENV)/bin/python
PIP := $(VENV)/bin/pip

.DEFAULT_GOAL := help
.PHONY: help setup run run-pilot test lint format build-corpus inspect-corpus build-index eval

help: ## List available commands
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-12s %s\n", $$1, $$2}'

setup: ## Create .venv with Python 3.12, install dependencies and git hooks
	$(PYTHON_BOOTSTRAP) -m venv $(VENV)
	$(PIP) install --upgrade pip
	$(PIP) install -r requirements-dev.txt
	# Editable install, so code changes under src/ take effect without reinstalling.
	$(PIP) install -e .
	$(VENV)/bin/pre-commit install

run: ## Run the Streamlit app in public-demo mode
	OLUSO_MODE=demo $(VENV)/bin/streamlit run app/Home.py

run-pilot: ## Run the Streamlit app in Private Pilot Mode (local only)
	OLUSO_MODE=pilot $(VENV)/bin/streamlit run app/Home.py

test: ## Run the test suite
	$(PY) -m pytest

lint: ## Lint, check formatting and scan for secrets
	$(VENV)/bin/ruff check .
	$(VENV)/bin/ruff format --check .
	git ls-files -z | xargs -0 $(VENV)/bin/detect-secrets-hook --baseline .secrets.baseline

format: ## Auto-fix lint issues and format code
	$(VENV)/bin/ruff check --fix .
	$(VENV)/bin/ruff format .

build-corpus: ## Parse the official PDFs in corpus/raw/ into corpus/processed/
	$(PY) scripts/build_corpus.py

inspect-corpus: ## Refresh test_passed in the register, REVIEW.md and the regulatory-notes table
	$(PY) scripts/inspect_corpus.py

build-index: ## Build the retrieval index (available from M2)
	@echo "build-index arrives in Milestone 2."

eval: ## Run the evaluation suites (available from M2, completed in M9)
	@echo "eval arrives in Milestone 2."
