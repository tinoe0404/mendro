VENV ?= .venv
PYTHON ?= $(VENV)/bin/python
PIP ?= $(VENV)/bin/pip
RUFF ?= $(VENV)/bin/ruff
MYPY ?= $(VENV)/bin/mypy
PYTEST ?= $(VENV)/bin/pytest
LINT_IMPORTS ?= $(VENV)/bin/lint-imports

.PHONY: help setup lint typecheck arch test eval-mutations detector-report dashboard-build check

help:
	@echo "Available targets:"
	@echo "  setup            - Create virtual environment and install dependencies"
	@echo "  lint             - Run ruff linter and format check"
	@echo "  typecheck        - Run mypy type checking"
	@echo "  arch             - Run import-linter architectural contract checks"
	@echo "  test             - Run pytest test suite with coverage"
	@echo "  eval-mutations   - Run mutation evaluation suite"
	@echo "  detector-report  - Run synthetic detector report"
	@echo "  dashboard-build  - Build Next.js dashboard"
	@echo "  check            - Run lint, typecheck, arch, and test"

setup:
	python3.12 -m venv $(VENV)
	$(PIP) install --upgrade pip
	$(PIP) install -r requirements.txt

lint:
	$(RUFF) check .
	$(RUFF) format --check .

typecheck:
	$(MYPY) --strict src/mendro/models src/mendro/verifier
	$(MYPY) src tests

arch:
	PYTHONPATH=src $(LINT_IMPORTS)

test:
	$(PYTEST) --cov=src/mendro --cov-report=term-missing tests/

eval-mutations:
	$(PYTHON) -m mendro.eval.mutations

detector-report:
	$(PYTHON) -m mendro.detector.report

dashboard-build:
	cd dashboard && npm run build

check: lint typecheck arch test

