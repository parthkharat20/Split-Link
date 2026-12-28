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
	$(PYTHON) scripts/check_correspondence.py
	cmp build/correspondence.json results/research/correspondence.json
	$(PYTHON) scripts/analyze_pairs.py results/research/paired
	cmp build/paired-summary.json results/research/paired-summary.json
	cmp build/paired.svg docs/figures/paired.svg
	$(PYTHON) scripts/manifest.py

.PHONY: paired
paired:
	$(PYTHON) scripts/paired_contention.py --out build/replication
	$(PYTHON) scripts/analyze_pairs.py build/replication --out build/replication

formal:
	$(PYTHON) scripts/verify_variants.py
	$(PYTHON) scripts/run_formal_checks.py

benchmark:
	$(PYTHON) scripts/run_conformance_pbt.py --episodes 300 --steps 25
	$(PYTHON) scripts/run_concurrency_eval.py --reps 5

.PHONY: container
container:
	git archive HEAD | docker build --build-arg SOURCE_REVISION=$$(git rev-parse HEAD) -f Dockerfile.research -t study-$$(git rev-parse --short=12 HEAD) -
	docker run --rm --network=none study-$$(git rev-parse --short=12 HEAD)
