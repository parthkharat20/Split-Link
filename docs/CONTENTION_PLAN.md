# Counterbalanced SQLite timing study

The first five pairs in each cell always ran the coarse coordinator first. Does the speed difference persist if either implementation can run first?

This repository records the plan before collecting the new measurements. It is an internal protocol, without third-party registration. Use 30 rounds with seed 20261228. Each round visits every combination of 2, 4, 8 and 16 independent orders and 100 or 200 ms of simulated gateway delay in random order. A separate shuffled list assigns 15 pairs per cell to each execution order. Each arm starts with fresh SQLite WAL state. There is no warm-up exclusion. Incomplete pairs or accounting errors invalidate the run. Keep failed runs separate.

The primary endpoint is the arithmetic mean of the paired coarse / split-phase elapsed time ratios for 16 orders at 200 ms. Report all eight cells, the two execution order means, and a 95% percentile interval from 10,000 resamples of pairs within order strata. Use the stored wall time in milliseconds (rounded to 0.01 ms), not rounded speedups. The timer includes thread startup through join. Scheduling and host activity remain uncontrolled. Individual requests in a batch are not independent replicates.
