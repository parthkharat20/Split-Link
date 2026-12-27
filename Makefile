PYTHON ?= python3
export PYTHONPATH := .
.PHONY: test demo records reproduce formal benchmark

test:
	$(PYTHON) -m pytest -q

demo:
	$(PYTHON) scripts/research_demo.py
	cmp build/settlement.json examples/settlement.json
	$(PYTHON) -m monitor.check build/settlement.json

records:
	$(PYTHON) scripts/export_openapi.py
	cmp build/openapi.json openapi.json
	$(PYTHON) scripts/check_records.py
	cmp build/contention.svg docs/figures/contention.svg

reproduce: records demo test

formal:
	$(PYTHON) scripts/verify_variants.py
	$(PYTHON) scripts/run_formal_checks.py

benchmark:
	$(PYTHON) scripts/run_conformance_pbt.py --episodes 300 --steps 25
	$(PYTHON) scripts/run_concurrency_eval.py --reps 5
