# Split-Link

A buyer approves a $90 order. The merchant ships $60 of goods immediately. The last item is delayed, the payment authorization changes twice and the buyer accepts a $28 replacement. Which authorization can collect the money, and what can the buyer verify later?

Split-Link is a research prototype for that sequence. It pairs symbolic models of settlement with a FastAPI and SQLite implementation, a local signing client and a separate checker for recorded events.

[Results](docs/REPORT.md) · [Protocol](docs/PROTOCOL_SPEC.md) · [Verification](docs/VERIFICATION.md) · [Worked example](docs/WALKTHROUGH.md) · [API schema](openapi.json)

## Reproduce the order

Use Python 3.13 from the repository root.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-research.txt
make reproduce
```

The command checks the stored records, creates an isolated order, compares its normalized [nine-event trace](examples/settlement.json) and runs the test suite. The buyer keeps the signing key locally. No provider credentials or payment account are needed. Expect **8,800 cents captured, 200 released and zero held**.

## Findings

- Removing the original retirement restriction exposes a nine-step counterexample. Three alternative settlement models pass 21 checks, including reachability witnesses. The two-rotation model covers a reduced protocol.
- Eight same-order races each admitted one request. A fresh process refused to retry an unresolved payment in both restart tests.
- A sequential item model preserves its one-payment limit through arbitrarily many authorization changes. Six completed API orders matched its transitions at depths from 1 to 16. The implementation check covers those traces only.
- For 16 independent orders at 200 ms of simulated delay, the coarse coordinator took **9.83×** as long on average across 30 paired ratios. Across all eight workloads, split-phase execution finished sooner in 239 of 240 pairs.

![Mean elapsed time ratios and stratified intervals for eight workloads](docs/figures/paired.svg)

The [measurement plan](docs/CONTENTION_PLAN.md), [raw pairs](results/research/paired/) and [analysis](scripts/analyze_pairs.py) accompany the report. Run `make paired` for a new timing study. Use `make container` for an isolated replay of the committed revision and `make formal` for the Tamarin and bounded checks. [Installation and interpretation](docs/VERIFICATION.md)

## Scope

The research API defaults to a mock gateway. The original AuthHorizon frontend is a legacy demo and does not implement the independent signing workflow. The [buyer example](client/buyer.py) and [research harness](scripts/research_demo.py) exercise that workflow. The protocol models a two-tier delay policy. It makes no legal compliance or production deployment claim.

[Security and operating modes](SECURITY.md) · [Changes](CHANGELOG.md) · [Citation](CITATION.cff) · [MIT license](LICENSE)
