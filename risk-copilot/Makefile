.PHONY: install check lint test frontend-build audit run clean-runtime

PYTHON := .venv/bin/python
PNPM := pnpm

install:
	$(PYTHON) -m pip install -e '.[dev]'
	$(PNPM) --dir frontend install

lint:
	$(PYTHON) -m ruff check backend
	$(PYTHON) -m ruff format --check backend
	$(PYTHON) -m compileall -q backend

test:
	$(PYTHON) -m pytest --cov=backend.app --cov-report=term-missing

frontend-build:
	$(PNPM) --dir frontend typecheck
	$(PNPM) --dir frontend build

check: lint test frontend-build

audit:
	$(PYTHON) -m pip_audit --local --skip-editable
	$(PNPM) --dir frontend audit --prod

run:
	$(PYTHON) -m backend.run

clean-runtime:
	@echo "Refusing to delete runtime automatically. Remove risk-copilot/runtime manually after review."
