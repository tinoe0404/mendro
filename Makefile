VENV ?= .venv
PYTHON ?= $(VENV)/bin/python
PIP ?= $(VENV)/bin/pip
RUFF ?= $(VENV)/bin/ruff
MYPY ?= $(VENV)/bin/mypy
PYTEST ?= $(VENV)/bin/pytest
LINT_IMPORTS ?= $(VENV)/bin/lint-imports

.PHONY: help setup lint typecheck arch test testbed-test v2-test livecheck episodes test-live eval-mutations eval-baselines detector-report detector-report-quick collector-smoke dashboard-build check frontend-install frontend-dev frontend-dev-remote frontend-dev-remote-admin frontend-check frontend-build frontend-smoke sandbox ballast reset fault-temp fault-logs fault-memory fault-db fault-config fault-stop signature-check verify-metrics agent-run

help:
	@echo "Available targets:"
	@echo "  setup                 - Create virtual environment and install dependencies"
	@echo "  lint                  - Run ruff linter and format check"
	@echo "  typecheck             - Run mypy type checking"
	@echo "  arch                  - Run import-linter architectural contract checks"
	@echo "  test                  - Run pytest test suite with coverage"
	@echo "  testbed-test          - Run testbed unit and sandbox guard tests"
	@echo "  test-live             - Run live integration tests (requires real psutil)"
	@echo "  collector-smoke       - Run collector smoke test CLI"
	@echo "  eval-mutations        - Run mutation evaluation suite"
	@echo "  eval-baselines        - Run baseline evaluation on fake evidence (writes evaluation/results_fake.csv)"
	@echo "  detector-report       - Run synthetic detector report (5 seeds)"
	@echo "  detector-report-quick - Run quick synthetic detector report (2 seeds, no figures)"
	@echo "  dashboard-build       - Build Next.js dashboard"
	@echo "  check                 - Run lint, typecheck, arch, and test"

setup:
	python3.12 -m venv $(VENV)
	$(PIP) install --upgrade pip
	$(PIP) install -r backend/requirements.txt

lint:
	$(RUFF) check backend testbed relay
	$(RUFF) format --check backend testbed relay

typecheck:
	$(MYPY) --config-file backend/pyproject.toml --strict backend/src/mendro/models backend/src/mendro/verifier backend/src/mendro/collector backend/src/mendro/storage backend/src/mendro/detector testbed
	$(MYPY) --config-file backend/pyproject.toml backend/src backend/tests testbed relay

arch:
	cd backend && PYTHONPATH=src ../$(LINT_IMPORTS)

test:
	cd backend && ../$(PYTEST) --cov=src/mendro --cov-report=term-missing tests/
	PYTHONPATH=. $(PYTEST) -v relay/tests/

testbed-test:
	PYTHONPATH=. $(PYTEST) -v testbed/tests/

v2-test:
	cd backend && ../$(PYTEST) -v tests/storage/test_sample_read_scores.py tests/collector/test_fault_label_contract.py tests/detector/test_replay.py tests/test_livecheck.py

livecheck:
	cd backend && PYTHONPATH=src ../$(PYTHON) -m mendro.livecheck $(ARGS)

episodes:
	PYTHONPATH=. $(PYTHON) -m testbed.episodes $(ARGS)

sandbox:
	PYTHONPATH=. $(PYTHON) -m testbed.scripts.sandbox

ballast:
	PYTHONPATH=. $(PYTHON) -m testbed.scripts.ballast

reset:
	PYTHONPATH=. $(PYTHON) -m testbed.scripts.reset

fault-temp:
	PYTHONPATH=. $(PYTHON) -m testbed.faults disk_temp_files start --mode accelerated

fault-logs:
	PYTHONPATH=. $(PYTHON) -m testbed.faults disk_logs start --mode accelerated

fault-memory:
	PYTHONPATH=. $(PYTHON) -m testbed.faults memory_leak start --mode accelerated

fault-db:
	PYTHONPATH=. $(PYTHON) -m testbed.faults service_down start --mode accelerated

fault-config:
	PYTHONPATH=. $(PYTHON) -m testbed.faults config_error start --mode accelerated

fault-stop:
	PYTHONPATH=. $(PYTHON) -m testbed.faults stop

signature-check:
	PYTHONPATH=. $(PYTHON) -m testbed.signature $(ARGS)

verify-metrics:
	cd backend && PYTHONPATH=src ../$(PYTHON) -m mendro.collector.verify_cli

agent-run:
	cd backend && PYTHONPATH=src ../$(PYTHON) -m mendro.run --db-path /var/lib/mendro/mendro.db --disk-path /sandbox $(ARGS)

test-live:
	cd backend && ../$(PYTEST) -m live -v tests/

eval-mutations:
	cd backend && ../$(PYTEST) tests/verifier/test_eval_mutations.py -q

eval-baselines:
	cd backend && PYTHONPATH=src ../$(PYTHON) -m mendro.verifier.evaluation $(ARGS)

detector-report:
	cd backend && PYTHONPATH=src ../$(PYTHON) -m mendro.detector

detector-report-quick:
	cd backend && PYTHONPATH=src ../$(PYTHON) -m mendro.detector --seeds 2 --train-samples 3000 --normal-samples 20000 --no-figures

collector-smoke:
	cd backend && PYTHONPATH=src ../$(PYTHON) -m mendro.collector --count 10 --interval 2

dashboard-build: frontend-build

frontend-install:
	cd frontend && npm ci

frontend-dev:
	cd frontend && NEXT_PUBLIC_MENDRO_VIEW=local npm run dev

frontend-dev-remote:
	cd frontend && NEXT_PUBLIC_MENDRO_VIEW=remote NEXT_PUBLIC_DATA_SOURCE=mock npm run dev -- -p 3001

frontend-dev-remote-admin:
	cd frontend && NEXT_PUBLIC_MENDRO_VIEW=remote NEXT_PUBLIC_DATA_SOURCE=mock NEXT_PUBLIC_MOCK_ROLE=admin npm run dev -- -p 3001

frontend-check:
	cd frontend && npm run lint && npx tsc --noEmit && npm run test && node scripts/check-static.mjs && node scripts/check-design.mjs

frontend-build:
	cd frontend && npm run build:local && npm run build:remote && node scripts/check-static.mjs && node scripts/bundle-report.mjs

frontend-smoke:
	cd frontend && node scripts/smoke.mjs

check: lint typecheck arch test
