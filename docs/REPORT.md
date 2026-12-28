# Settlement authority during split fulfillment

**Parth Bhagwat Kharat**

Research software report · December 2026

## What must survive authorization rotation?

A merchant may need an old handle to explain an earlier payment. Keeping that record must not grant a second opportunity to settle the same item. We examine this distinction in a symbolic model and in a mock payment implementation. Their evidence is complementary. We have no proof that every implementation execution refines the model.

The reference theory relies on a retirement restriction. Omitting it gives a nine-step counterexample to P2. Three alternative models isolate the part of the protocol that decides which authorization can still spend. This matters because the old identifier can remain useful as evidence after its spending right has expired.

| Model | Result | Interpretation |
|---|---|---|
| Naive split capture | 4/4 safety claims falsified | Negative control |
| Restricted reference | 4 safety claims and 3 witnesses verified | Conditional on the retirement restriction |
| Reference without retirement restriction | P2 falsified in 9 steps | The original conclusion depends on the restriction |
| Linear settlement authority | 9/9 checks verified | One rotation, separate historical handle |
| Per-item settlement slots | 9/9 checks verified | One rotation, spent items stay spent |
| Reduced two-rotation model | 3/3 checks verified | Settlement only, two items |

The two one-rotation theories each include five safety checks and four reachability witnesses. The witnesses rule out selected vacuous successes, including a stock capture followed by rotation and delayed settlement. The two-rotation result covers settlement only. These Tamarin checks do not establish arbitrary rotation depth, implementation refinement, dispute completeness or universal non-equivocation.

An independent bounded search found satisfying traces for all five naive cases. The five corresponding Split-Link queries were unsatisfiable through six steps. The bound applies to those queries alone.

The 21 additional checks comprise 12 safety checks and nine witnesses across three models. They include related statements under different encodings. [Model assumptions and commands](../formal/README.md)

## What changes after the second rotation?

For one arbitrary item, let the state be its current epoch, a spent bit and a count of accepted payments. The [transition rule](../formal/settlement.py) checks the epoch and the bit. The count is an observation only. Rotation increments the epoch while retaining the bit, and payment for another item leaves this slot alone.

The invariant says that the epoch is nonnegative and the count equals one exactly when the bit is set, and zero otherwise. Z3 found no violation in the base or preservation checks, nor in four consequences for current authority, payment count, rotation and unrelated items. Two satisfiable cases check that the preconditions permit rotation after payment and payment after rotation. Induction covers any finite number of sequential steps in this abstraction. It assumes a single history, atomic transitions and stable item identities. Concurrency, signatures, amounts, consent and failure recovery lie outside this argument.

We then executed the research API against the mock processor after 1, 2, 3, 4, 8 and 16 rotations. The [projection](../monitor/correspondence.py) first requires a complete trace from the order checker. It maps each change of handle to the next epoch and each captured cart index to its slot, then applies the same transition in concrete mode. All [six histories](../results/research/correspondence.json) preserved the two already paid slots and settled the replacement once. This tests the mapping on selected histories. An omitted event, an unobserved processor effect or an execution outside this sample could still invalidate the correspondence.

## Buyer-held evidence

A local client generated its own signing key, recomputed the cart commitment and checked the merchant identity and promised date. It authorized three $30 items. Two items shipped first. The remaining authorization rotated twice. A delay triggered mandatory opt-in and the server rejected early fulfillment. The buyer then signed a $28 replacement. The final ledger contained $88 captured, $2 released and $0 held. The offline verifier accepted the bundle with a buyer-retained checkpoint.

The example uses an in-process API, mock gateway and a test merchant key pinned by the harness. Independent key distribution remains an assumption. The nine-event settlement checker inspects ordering, handle changes, consent and balance. A detectable sequence gap or an outstanding balance prevents a complete verdict. A deleted suffix after settlement may go unnoticed. The event stream alone cannot authenticate its producer.

With Python 3.13.4 on macOS arm64, the nine-event trace took **5.00 µs at p50, 5.54 µs at p95 and 7.13 µs at p99**. The [microbenchmark](../results/research/monitor.json) runs 500 warm-ups and 10,000 in-memory checks. Timing excludes JSON parsing, signature verification, database work and payment calls.

## Independent orders and write locks

The coarse implementation holds the database write lock during a simulated payment. The split-phase implementation commits its reservation first. To separate the timing result from run order, we specified a [counterbalanced study](CONTENTION_PLAN.md) in commit [10cd226](https://github.com/parthkharat20/Split-Link/commit/10cd2262bb71f457d36c648520aa6f52c5405d03) before measuring. The design followed the pilot below. It was recorded locally without external registration.

Each pair ran the same workload on fresh databases. We shuffled workloads within rounds and ran each implementation first 15 times per cell. The unit of analysis is a pair. A ratio above one favors split-phase execution. The final two means split the pairs by which coordinator ran first.

| Delay | Orders | Mean | Median | 95% interval | Coarse first | Split first | Split faster |
|---|---:|---:|---:|---:|---:|---:|---:|
| 100 ms | 2 | 2.070 | 1.968 | 1.960–2.247 | 2.189 | 1.950 | 30/30 |
| 100 ms | 4 | 4.243 | 4.456 | 4.068–4.408 | 4.155 | 4.332 | 30/30 |
| 100 ms | 8 | 6.683 | 7.010 | 5.990–7.281 | 6.431 | 6.936 | 29/30 |
| 100 ms | 16 | 8.304 | 8.822 | 7.468–9.104 | 8.081 | 8.526 | 30/30 |
| 200 ms | 2 | 2.104 | 2.118 | 2.073–2.132 | 2.119 | 2.089 | 30/30 |
| 200 ms | 4 | 4.059 | 4.118 | 3.882–4.228 | 4.137 | 3.980 | 30/30 |
| 200 ms | 8 | 7.068 | 7.042 | 6.851–7.294 | 7.214 | 6.921 | 30/30 |
| 200 ms | 16 | 9.831 | 10.187 | 8.805–10.830 | 10.404 | 9.259 | 30/30 |

The primary estimate was **9.831×** at 16 orders and 200 ms. The 1.145 difference between the order-specific means warrants reporting both strata. Across 480 timed batches, all 3,600 shipment requests succeeded and the accounting checks passed. The first pair, eight orders at 100 ms, took 1,333.60 ms with the coarse lock and 3,448.72 ms with split-phase execution. We retained that reversal. The samples cannot distinguish a scheduling delay from another cause.

The [analysis](../scripts/analyze_pairs.py) resamples pairs 10,000 times within execution order, reporting the 2.5th and 97.5th percentiles of the mean ratio. Intervals describe within-run variation under exchangeability within each stratum. Host load may correlate adjacent timings. These are pointwise intervals on one macOS arm64 machine with SQLite 3.49.1, with no adjustment for comparisons across workloads. Sleeping payment calls approximate waiting time only. [Per-request samples and run metadata](../results/research/paired/)

### Fixed-order pilot

Each pilot cell uses five repetitions on independent orders with a mock gateway. The coarse coordinator holds SQLite’s write lock across the gateway call. Split-phase execution commits the reservation and releases the lock before the call. The table reports mean wall time and mean of the per-repetition speedup ratios.

| Injected delay | Orders | Coarse mean | Split-phase mean | Ratio, mean ± sample SD |
|---|---:|---:|---:|---:|
| 100 ms | 2 | 251.63 ms | 123.60 ms | 2.04 ± 0.12 |
| 100 ms | 4 | 595.89 ms | 136.98 ms | 4.35 ± 0.11 |
| 100 ms | 8 | 1,388.47 ms | 178.95 ms | 7.86 ± 1.03 |
| 100 ms | 16 | 2,744.78 ms | 281.84 ms | 10.11 ± 2.48 |
| 200 ms | 2 | 463.14 ms | 223.32 ms | 2.07 ± 0.13 |
| 200 ms | 4 | 986.43 ms | 244.72 ms | 4.03 ± 0.28 |
| 200 ms | 8 | 2,129.49 ms | 285.05 ms | 7.54 ± 1.12 |
| 200 ms | 16 | 4,108.67 ms | 394.37 ms | 10.71 ± 1.91 |

![Five paired throughput ratios per configuration](figures/contention.svg)

At 16 orders and 200 ms delay, mean lock hold was 214.57 ms in the coarse coordinator and 3.10 ms in split-phase execution. The largest group also shows substantial run-to-run variation. Each ratio is computed within a pair before averaging. Dividing the displayed wall-time means will give a different estimate.

The simulator used SQLite WAL, an in-process test client and sleeping gateway calls on an eight-CPU arm64 machine. With only five pairs per cell, scheduling effects and the order of measurement could materially change the estimate. [Per-request samples and run summaries](../results/research/contention.json)

## Same-order races and recovery

Two races at each of 2, 4, 8 and 16 workers tested duplicate stock shipment and simultaneous use of one replacement capability. Each admitted one request. The others returned conflicts. The six fault checks covered four gateway timeouts, an inconsistent capture response and conflicting reuse of a request key. The harness found no accounting discrepancy in those trials.

An earlier state-machine test continued as if a gateway outcome were known after an inconsistent response. The observed HTTP 409 identified a disagreement with that reference state. The reference now records uncertainty, checks rejection of further settlement and validates unchanged balances. Separate [restart tests](../tests/protocol/test_research.py) open the database in another Python process after reservation or an uncertain capture. Both cases remain locked when the new gateway has no matching receipt. This protects against an unconfirmed retry at the cost of manual reconciliation.

## Stateful testing

The [recorded run](../results/research/conformance.json) requested 300 examples of up to 25 steps. Hypothesis executed 308 machine teardowns and 6,340 rule invocations. It recorded 304 rejected invalid actions, 3,356 successful evidence checks and no detected invariant violation. Invocations include skipped or rejected operations. Checks can revisit the same order. These counts do not represent independent purchases. The state machine uses isolated demo databases, while the worked example separately exercises the credentialed research profile.

## Interpretation

The [Tamarin manual](https://tamarin-prover.com/manual/master/book/007_property-specification.html) explains the difference between existence witnesses and universal trace properties. [SpecMon](https://arxiv.org/abs/2409.02918) provides a point of comparison for runtime monitoring. Our checker consumes application events after commit and is handwritten. It has no verified mapping from implementation calls to symbolic transitions.

Questions still open include arbitrary rotation depth in the full protocol, independently verifiable payment-processor receipts, log completeness after the latest buyer checkpoint and safe automatic resolution of uncertain requests. No live gateway measurement is used in the timing results.
