# Common tasks. Run `make help` to list them.
# All commands use the project virtual environment in .venv (Python 3.12).

PYTHON_BOOTSTRAP ?= python3.12
VENV := .venv
PY := $(VENV)/bin/python
PIP := $(VENV)/bin/pip

.DEFAULT_GOAL := help
.PHONY: help setup run run-pilot test lint format build-corpus inspect-corpus download-model build-index eval replay-search eval-ask generate-orgs eval-classification

help: ## List available commands
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-15s %s\n", $$1, $$2}'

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

download-model: ## Cache the embedding model locally (once, needs internet; then works offline)
	$(PY) scripts/download_model.py

build-index: ## Embed the corpus chunks into corpus/index/ (run after build-corpus)
	$(PY) scripts/build_index.py

eval: ## Score retrieval against the golden set; writes evals/results/ and docs/evaluation.md
	$(PY) scripts/eval_retrieval.py

replay-search: ## Replay the live run's saved search queries: passages shown, old vs new (offline)
	$(PY) scripts/replay_search.py

eval-ask: ## Ask the Law with real providers: refusals and citations (needs keys; spends quota)
	OLUSO_LLM_CACHE=true $(PY) scripts/eval_ask.py

generate-orgs: ## Regenerate the fictional organisations in data/showcase/ and data/eval_orgs/
	$(PY) scripts/generate_orgs.py

eval-classification: ## Score registration and tier rules on the fictional organisations
	$(PY) scripts/eval_classification.py
