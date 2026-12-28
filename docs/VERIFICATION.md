# Reproducing the evaluation

After [environment setup](../README.md), run the following commands at the repository root.

| Command | What it does |
|---|---|
| `make records` | Checks theory hashes, telemetry totals, the example trace and contention summaries and regenerates the chart. |
| `make demo` | Executes the signed research checkout twice rotated, compares its trace and times the checker. |
| `make test` | Runs the unit, stateful, restart and integration tests. The Tamarin smoke test skips if the binary is absent. |
| `make benchmark` | Runs 300 configured examples and five contention rounds per delay and worker count. |
| `make formal` | Checks every variant, the reference controls and the bounded model. Requires Tamarin and Maude. |
| `make paired` | Collects 240 new pairs in a new `build/replication/` directory and recomputes intervals. Move any earlier run before repeating. |
| `make container` | Builds from Git HEAD using Docker, then runs the Python reproduction without network access. |

`make reproduce` runs the first three checks. It also proves the sequential slot invariant, projects six new orders, checks the saved pairs against the schedule and regenerates their table and figure. The runtime manifest at `build/manifest.json` reports the source revision, package versions and file hashes. The measurement, formal and container targets are separate. Every target writes fresh output under `build/`. Check [saved records](../results/research/) against the [report](REPORT.md). Timing values and Hypothesis exploration counts can vary across runs. Keep a new measurement with its environment and revision.

## What was run

The reference environment was Python 3.13.4 on macOS arm64, Tamarin 1.12.0, Maude 3.5.1 and Z3 from the [Python dependency snapshot](../requirements-research.txt). The [workflow](../.github/workflows/verify.yml) separates the Python suite, frontend, offline container and Linux prover checks. The Linux job checks both archive digests before installing the provers. It saves structured prover reports. Dispatch the workflow manually for a new Linux timing study, or push to a `research/replication-*` branch. Keep each machine’s results separate. Container build requires package downloads and a Git checkout. The container omits Tamarin, the frontend and fresh timing collection.

The full study requires all [model controls](../formal/README.md) to behave as described. A prover warning or timeout is a failed verification. An exit code of zero from the prover alone is insufficient.

## Older observations

JSON files immediately under `results/` and the original PNGs describe earlier revisions. The historical sandbox example is independent of the current mock measurements. Use the dated JSON in `results/research/` for current comparisons.
