# Split-Link (`AuthHorizon`)

Formal symbolic verification (`Tamarin Prover 1.12.0` + bounded `Z3 5.4.1`) and a crash-safe runtime (`FastAPI` + `SQLite WAL`) for **delegated dynamic linking in deferred split-capture e-commerce payments**.

* **Repository:** [`https://github.com/parthkharat20/Split-Link`](https://github.com/parthkharat20/Split-Link)
* **Release Tags:**
  * `v0-hackathon`: Unhardened prototype (`500afad`, `10/10` baseline exploits succeed in [`results/baseline.json`](results/baseline.json)).
  * `v1-split-link-freeze`: Initial freeze (`82b5abe`, intact and unmodified; note time-rot failure post-Dec 2026 fixed in `v1.1`).
  * `v1.1` / `main` (`HEAD`): Adds `create_order` clock injection, [`tests/protocol/test_authenticated_exploits.py`](tests/protocol/test_authenticated_exploits.py), Tamarin restriction ablation, 5-repetition concurrency telemetry, and verified documentation.
* **Key Documentation:** [`docs/REPORT.md`](docs/REPORT.md) | [`docs/VERIFICATION.md`](docs/VERIFICATION.md) | [`docs/PROTOCOL_SPEC.md`](docs/PROTOCOL_SPEC.md) | [`docs/WALKTHROUGH.md`](docs/WALKTHROUGH.md)

*(This project focuses solely on payment-protocol verification and transactional consistency; LLM agent indirect prompt-injection benchmarks live separately in `paygate-bench`.)*

---

## 1. Research Question & Problem Context

When a store obtains one checkout card hold (e.g., `$90.00`) and later captures partial amounts, swaps an out-of-stock item, renews an expiring authorization handle, or delays shipment across weeks, **how can an offline verifier establish consent and settlement integrity from signed records alone without trusting the merchant's server state?**

Standard Payment Service Provider (PSP) APIs create a three-way structural mismatch between payment authentication principles, consumer delay-consent rules, and gateway state visibility:

1. **Dynamic Linking Principles (Domain Motivation):** EU `PSD2 RTS Article 5` ([Commission Delegated Regulation (EU) 2018/389](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX%3A32018R0389)) motivates strong customer authentication codes bound to exact `(amount, payee)` pairs, invalidating prior approval if amounts or recipients change post-checkout.
2. **Two-Tier Delay Consent Rules (Domain Motivation):** US `FTC 16 CFR Part 435` (*Mail, Internet, or Telephone Order Merchandise Rule*) distinguishes initial definite delays `<= 30` days (silent opt-out permitted past notice deadline) from delays `> 30` days, indefinite dates, or secondary rounds `>= 2` (affirmative opt-in mandatory or automatic cancellation).
3. **Observed Gateway Semantics ([`evidence/paypal-sandbox-run.json`](evidence/paypal-sandbox-run.json)):** Recorded Nov 2026 PayPal REST v2 Sandbox traces show `GET /v2/payments/authorizations/{id}` returning gross hold `amount` (`"90.00"` USD), coarse `status` (`CREATED`/`CAPTURED`/`VOIDED`), `expiration_time` (`29` days), and a `rel: "reauthorize"` link while **omitting `remaining_amount`** and providing zero cryptographic binding between partial captures, line items, and post-checkout buyer consent. Per PayPal Payments v2 documentation (`POST /v2/payments/authorizations/{id}/reauthorize`), rotating an authorization after the `3`-day honor window yields a new authorization handle (`auth_1 != auth_0`). *(Note: the archived sandbox JSON captures live `CREATE`, `CAPTURE`, `VOID`, and `rel: "reauthorize"` HATEOAS links; live `/reauthorize` execution was not captured in that trace and is modeled per documented API behavior.)*

*(Regulations are cited strictly as engineering domain motivation; Split-Link makes no claim of legal compliance or formal certification.)*

---

## 2. Threat Model & Protocol Architecture

Split-Link partitions roles into a trusted buyer signing key (`sk_B`), an untrusted post-checkout merchant server (`SQLite WAL` + FastAPI endpoints, compromisable under `Reveal_Merchant_Key(M)` in Tamarin), an honest-but-semantic-blind PSP enforcing currency sums (`captured <= total`), a Dolev-Yao network adversary, and an offline zero-trust arbitrator (`verify_dispute_bundle`):

![Split-Link Trust Boundaries and Protocol Architecture](docs/figures/architecture_trust_boundaries.png)

```mermaid
sequenceDiagram
    participant B as Buyer Client (sk_B, pk_B, STH_k Store)
    participant M as Merchant FastAPI + SQLite WAL
    participant P as PSP (PayPal v2 Model)
    participant A as Offline Arbitrator

    B->>M: POST /api/orders/create -> integer cents + Cart Merkle H_cart
    M->>P: Authorize hold (auth_0, total_cents, epoch 0)
    B->>M: Sign AuthCommit (order_ref, auth_0, H_cart, pk_B != pk_M)
    Note over M,P: Split-Phase Intent (Phase A <5ms BEGIN IMMEDIATE -> Phase B RPC -> Phase C Commit)
    M->>P: Capture in-stock subset (final_capture=false)
    M->>P: POST /reauthorize -> auth_1 != auth_0, h_1 = H(h_0|auth_0|auth_1|rem_cents)
    M->>B: Merchant-signed Delay Notice N_{i,r} + one-time capability nonce
    B->>M: Ed25519 ConsentPayload_k (WAIT/SWAP/CANCEL + bound auth_1, h_1, N_{i,r})
    M-->>B: Counter-signed Witness Checkpoint STH_k = Sign(sk_M, chain_head_k, balances)
    B->>A: Exported Bundle + STH_k -> verify_dispute_bundle(pk_M, pk_B, Bundle, STH_k)
```

Five protocol and runtime modules enforce properties `P1–P5`:
* **Cart Merkle Root & Key Separation (`P1`):** [`backend/protocol/merkle.py`](backend/protocol/merkle.py) and [`backend/protocol/receipts.py`](backend/protocol/receipts.py) bind checkout line items in integer cents (`H_cart`) and reject `pk_B == pk_M` at order creation (`400 Bad Request`) and arbitration (`PKI_KEY_CONFUSION`).
* **Monotonic Reauthorization Chain (`P2`):** [`backend/main.py`](backend/main.py) and `ReauthEpochModel` link each handle rotation via SHA-256 chain `h_r` and mark prior handles `retired = True`.
* **FTC Two-Tier Clock & Acyclic FSM (`P3`):** [`backend/protocol/state_machine.py`](backend/protocol/state_machine.py) and [`backend/clock.py`](backend/clock.py) prevent transitions out of `COMPLETED`/`VOIDED` (`409`), block late notices on `SHIPPED`/`CANCELLED` items (`409`), restrict swaps to a server-authoritative catalog (`<= held_cents`), and force auto-voiding after expired Tier-2 deadlines.
* **Dual-Signed Consent Chain & Witness Checkpoints (`P4`):** [`backend/evidence.py`](backend/evidence.py), [`backend/protocol/arbitrator.py`](backend/protocol/arbitrator.py), and [`scripts/verify_dispute.py`](scripts/verify_dispute.py) require single-use hashed capabilities, verify column-to-JSON equality, and verify merchant counter-signed `STH_k` checkpoints offline without database access or private keys.
* **Split-Phase `GatewayIntent` Locking (`P5`):** [`backend/gateway/intent_runner.py`](backend/gateway/intent_runner.py) and [`backend/reconciler.py`](backend/reconciler.py) release SQLite `BEGIN IMMEDIATE` locks before external gateway RPCs, reconcile exact integer `gross - SUM(settled_captures)` balances (`0`-cent tolerance), fail closed (`504`/`UNKNOWN`) on timeouts, and enforce `captured + held + voided == total` on every commit.

---

## 3. Formal & Empirical Verification Summary

Reproduced in full after `v1.1` clock-injection fixes (`2026-12-15`, [`docs/VERIFICATION.md`](docs/VERIFICATION.md)):

| Verification Layer | Artifact / Script | Result Summary & Scope Qualification |
| :--- | :--- | :--- |
| **Tamarin `1.12.0` (`Maude 3.5.1`) — Naive Model** | [`formal/naive_split_capture.spthy`](formal/naive_split_capture.spthy), [`results/formal_verification.json`](results/formal_verification.json) | `exec_baseline_capture` verified (`8` steps); **`P1–P4`: `4/4` falsified** (`7, 16, 5, 6` steps) in `1.07s`. |
| **Tamarin `1.12.0` — `Split-Link` Model** | [`formal/split_link.spthy`](formal/split_link.spthy), [`results/formal_verification.json`](results/formal_verification.json) | `3/3` honest `exists-trace` (`25, 9, 13` steps) verified; **`P1–P4`: `4/4` `all-traces` verified** (`111, 11, 77, 12` steps, `17.35s`) under ideal crypto, 1 delayed item, 1 reauth hop (`E0->E1`), `not(MerchantKeyLeaked(M))` on `P4`, and trace restriction `RetiredAuthCannotBeUsed`. |
| **Tamarin Restriction Ablation** | [`scripts/run_formal_checks.py`](scripts/run_formal_checks.py) (`restriction_ablation_no_retired_auth`) | Removing `RetiredAuthCannotBeUsed` causes **`P2_reauth_exclusivity` to falsify in `9` steps** (`29.69s`) because `!AuthHandle` is modeled as persistent (`P1, P3, P4` still verify). |
| **Bounded `Z3 5.4.1` (`STEPS=6`)** | [`formal/z3_protocol_check.py`](formal/z3_protocol_check.py) | `Baseline-CaaS`: **`5/5` `sat`** counterexamples; `Split-Link`: **`5/5` `unsat`** (exhaustive no-counterexample guarantee **within `STEPS=6` and stated finite bounds**, not unbounded). |
| **Pytest Suite (Unit + Formal + Runtime + Auth Exploits)** | `.venv/bin/pytest -q` | **`112 passed`** (`0` failed, `0` skipped), including wall-clock drift checks (`2026-10-15` & `2027-03-15`) and [`tests/protocol/test_authenticated_exploits.py`](tests/protocol/test_authenticated_exploits.py). |
| **Baseline Exploit Suite (`E01–E10`) + Honest Audit** | [`tests/exploits/test_baseline_exploits.py`](tests/exploits/test_baseline_exploits.py), [`results/baseline.json`](results/baseline.json), [`results/split_link_exploits.json`](results/split_link_exploits.json) | `v0-hackathon`: **`10/10 EXPLOITED`** -> `Split-Link`: **`10/10 BLOCKED`**. Honest audit shows `E02, E03, E05, E06, E08` and `E07` Part B failed incidentally on `v1` baseline tests (`401`/old payload schema missing `seq`/Part A abort); new [`test_authenticated_exploits.py`](tests/protocol/test_authenticated_exploits.py) verifies **`7/7` targeted authenticated attack-and-control checks (`E01–E10`)** pass. |
| **Concurrency Races, 5-Rep Lock Ablation, Crash Matrix** | [`scripts/run_concurrency_eval.py`](scripts/run_concurrency_eval.py), [`results/concurrency_crash_eval.json`](results/concurrency_crash_eval.json) | `8/8` `Barrier(2/4/8/16)` races give single `200` winner (`0` errors); `6/6` fault/timeout cases fail closed (`0` errors); 5-rep ablation yields **`11.01x +/- 1.25x`** at `200ms N=16` (`8.88x +/- 2.45x` at `100ms N=16`) with SQLite lock hold reduced from `216.18 ms` to `3.16 ms`. |
| **Hypothesis Stateful Conformance** | [`tests/protocol/test_hypothesis_conformance.py`](tests/protocol/test_hypothesis_conformance.py), [`results/conformance_pbt.json`](results/conformance_pbt.json) | **`306` episodes** (`6,626` state transitions, `319` rejected probes, `2,174` offline arbitrations) in `46.34s`: **`0` violations**. |

![Tamarin Proof Steps and Restriction Dependency](docs/figures/formal_verification_summary.png)

![5-Repetition Lock Contention Ablation and Write-Lock Hold Time](docs/figures/lock_ablation.png)

---

## 4. Three Real Design Defects Caught During Verification

1. **PKI Role-Key Confusion (`Tamarin`):** Modeling one shared `!Ltk($Agent, ~sk)` key table let an adversary holding leaked merchant key `sk_M` instantiate `$B = $M` and forge consent (`P1`/`P3` falsified in `16` steps). Separating `Register_Buyer_Key` / `Register_Merchant_Key` in `split_link.spthy` and enforcing `pk_B != pk_M` across order creation (`400 Bad Request`) and `verify_dispute_bundle` closes this attack class.
2. **Post-Settlement Notice Desynchronization (`Z3 STEPS=6`):** Early Z3 transitions allowed `ACT_NOTICE` / `ACT_REAUTH` to increment `delay_round` after item 2 had settled (`sat` on `P1–P3`). Adding non-terminal item/order checks (`Not(item2_settled[t])` in Z3, `409 Conflict` in FastAPI) eliminated the desync (`5/5 unsat`).
3. **Superseded Multi-Round Delay Arbitration (`Hypothesis`):** Stateful fuzzing uncovered a valid trace where notice `N2` (`delay_round=2`) superseded `N1` (`delay_round=1`) before consent, yet `verify_dispute_bundle` wrongly demanded opt-in on superseded `N1` (`FTC_TIER2_MISSING_OPT_IN`). Updating [`backend/protocol/arbitrator.py`](backend/protocol/arbitrator.py#L311-L335) to evaluate the highest `delay_round` notice per item fixed the mismatch (`test_arbitrator_handles_superseded_multiround_notices`).

---

## 5. Honest Scope Boundaries & Limitations

* **Formal Modeling Assumptions:** `split_link.spthy` verifies `P1–P4` under ideal cryptography (symbolic hashes/signatures), `1` delayed SKU, `1` `/reauthorize` transition (`E0 -> E1`), `not(MerchantKeyLeaked(M))` on `P4`, and trace restriction `RetiredAuthCannotBeUsed` (which, when removed, causes Tamarin to falsify `P2` in `9` steps). `Z3` checks exhaust finite horizon `STEPS=6` (`CAP_CENTS=9000`) rather than unbounded executions, and no automated proof links Tamarin/Z3 specs to Python code.
* **Simulated PSP & Artificial Contention Baseline:** Multi-worker concurrency and crash benchmarks run in-process via `TestClient` against `RLock`-guarded `MockPayPalGateway` injecting `time.sleep` delays (`100 ms`/`200 ms`). `coarse_blocking` intentionally holds SQLite `BEGIN IMMEDIATE` across RPC delays as a diagnostic baseline; high multi-threaded wakeup jitter drives significant variance (`+/- 2.45x` at `100ms N=16`). Live WAN PayPal concurrency and live `/reauthorize` API calls remain untested.
* **Self-Authored Oracles & Frontend Status:** Both `E01–E10` (`test_baseline_exploits.py` / `test_authenticated_exploits.py`) and the Hypothesis state oracle were written alongside the implementation. [`frontend/`](frontend/) React sources remain built for the pre-hardening UI and are not wired to `/consent-challenge` Ed25519 browser signing. Local server merchant keys derive from `SPLITLINK_MERCHANT_KEY_SEED` (`backend/evidence.py`); if `sk_M` leaks before `STH_k` is archived or buyer loses `STH_k`, offline non-equivocation (`P4`) does not hold.

---

## 6. Repository Structure

* [`formal/`](formal/) — Tamarin theories (`naive_split_capture.spthy`, `split_link.spthy`, `sanity_tamarin.spthy`) and bounded `Z3` checker (`z3_protocol_check.py`).
* [`backend/protocol/`](backend/protocol/) — Integer-cent arithmetic (`money.py`), Cart Merkle tree (`merkle.py`), Ed25519 receipts & `/reauthorize` lineage (`receipts.py`), FTC/FSM rules (`state_machine.py`), and offline arbitrator (`arbitrator.py`).
* [`backend/gateway/`](backend/gateway/) — Split-phase `GatewayIntent` coordinator (`intent_runner.py`), trace-calibrated `mock_gateway.py`, and PayPal client (`paypal_gateway.py`).
* [`backend/`](backend/) — FastAPI runtime (`main.py`), minor-unit ORM models (`models.py`), signature-chain evidence engine (`evidence.py`), reconciler (`reconciler.py`), and injectable wall-clock helper (`clock.py`).
* [`tests/`](tests/) — `112`-test default pytest suite (`backend/tests/`, `tests/formal/`, `tests/protocol/` including `test_authenticated_exploits.py`) plus `v0` baseline matrix (`tests/exploits/test_baseline_exploits.py`).
* [`scripts/`](scripts/) — Reproducibility runners (`run_formal_checks.py`, `run_baseline_exploits.py`, `run_concurrency_eval.py`, `run_conformance_pbt.py`, `verify_dispute.py`, `generate_figures.py`).
* [`docs/`](docs/) — Technical report (`REPORT.md`), verification audit ledger (`VERIFICATION.md`), protocol spec (`PROTOCOL_SPEC.md`), development walkthrough (`WALKTHROUGH.md`), and generated diagrams (`docs/figures/`).

---

## 7. Reproducing All Results Locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt

# 1. Full unit, formal Z3/Tamarin well-formedness, authenticated exploit, concurrency, and conformance suite
.venv/bin/pytest -q

# 2. Full Tamarin + restriction ablation + Z3 formal verification report
.venv/bin/python scripts/run_formal_checks.py --output results/formal_verification.json

# 3. Baseline E01-E10 exploit matrix (frozen v0-hackathon vs HEAD worktree)
.venv/bin/python scripts/run_baseline_exploits.py --ref v0-hackathon --output results/baseline.json
.venv/bin/python scripts/run_baseline_exploits.py --ref HEAD --output results/split_link_exploits.json

# 4. Barrier(2/4/8/16) races, 5-repetition lock ablation, and 6-case crash/timeout matrix
.venv/bin/python scripts/run_concurrency_eval.py --reps 5 --output results/concurrency_crash_eval.json

# 5. Full 300-episode x 25-step Hypothesis model-to-code conformance
.venv/bin/python scripts/run_conformance_pbt.py --episodes 300 --steps 25 --output results/conformance_pbt.json

# 6. Offline zero-trust dispute CLI verifier
.venv/bin/python scripts/verify_dispute.py --bundle <bundle.json> --checkpoints <sth.json>

# 7. Regenerate architecture diagram and evaluation plots
python3 scripts/generate_figures.py  # requires matplotlib + Graphviz dot
```

---

## License

MIT — see [LICENSE](LICENSE).
