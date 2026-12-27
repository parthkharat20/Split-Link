# Reproducing the evaluation

After [environment setup](../README.md), run the following commands at the repository root.

| Command | What it does |
|---|---|
| `make records` | Checks theory hashes, telemetry totals, the example trace and contention summaries and regenerates the chart. |
| `make demo` | Executes the signed research checkout twice rotated, compares its trace and times the checker. |
| `make test` | Runs the unit, stateful, restart and integration tests. The Tamarin smoke test skips if the binary is absent. |
| `make benchmark` | Runs 300 configured examples and five contention rounds per delay and worker count. |
| `make formal` | Checks every variant, the reference controls and the bounded model. Requires Tamarin and Maude. |

`make reproduce` runs the first three checks. Run the final two separately for the full study. Every target writes fresh output under `build/`. Check [saved records](../results/research/) against the [report](REPORT.md). Timing values and Hypothesis exploration counts can vary across runs. Keep a new measurement with its environment and revision.

## What was run

The reference environment was Python 3.13.4 on macOS arm64, Tamarin 1.12.0, Maude 3.5.1 and Z3 from the [Python dependency snapshot](../requirements-research.txt). The local suite passed 135 tests with the prover installed. The standard hosted workflow runs the Python checks and frontend build. It does not install Tamarin.

The full study requires all [model controls](../formal/README.md) to behave as described. A prover warning or timeout is a failed verification. An exit code of zero from the prover alone is insufficient.

## Older observations

JSON files immediately under `results/` and the original PNGs describe earlier revisions. The historical sandbox example is independent of the current mock measurements. Use the dated JSON in `results/research/` for current comparisons.
