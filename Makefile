.PHONY: preflight test verify-stack demo-meridian-live export-report eval-benchmark

PYTHON ?= python

preflight:
	$(PYTHON) agent/scripts/preflight.py

test:
	cd agent && $(PYTHON) -m pytest

verify-stack:
	$(PYTHON) agent/scripts/verify_hackathon_stack.py --query "Delaware statutory prejudgment interest rate 6 Del. C. 2301"

demo-meridian-live:
	cd agent && MODEL_PROVIDER=$${MODEL_PROVIDER:-nebius} CASE_DIR=../cases/meridian-invoice-audit bash helper run --turns 30

export-report:
	@if [ -z "$(RUN_ID)" ]; then \
	  echo "Usage: make export-report RUN_ID=<exact_saved_run_id>"; \
	  exit 2; \
	fi
	$(PYTHON) run_forensics_and_export.py $(RUN_ID)

eval-benchmark:
	cd agent && $(PYTHON) benchmark/compare_baseline_vs_verisight.py
