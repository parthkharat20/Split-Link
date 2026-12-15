# Split-Link (`AuthHorizon`) Architecture & Implementation Walkthrough

This document provides a module-by-module engineering walkthrough of how the unhardened prototype (`v0-hackathon`) fails, how the formal `Tamarin` / `Z3` models correspond to the runtime mechanisms, and how each subsystem is structured and verified.

---

## 0. Unhardened Baseline (`v0-hackathon`, `10/10 EXPLOITED`)

Commit `500afad` (`v0-hackathon`) preserves the initial prototype so the ten baseline exploit scripts in [`tests/exploits/test_baseline_exploits.py`](../tests/exploits/test_baseline_exploits.py) can be executed reproducibly inside a detached worktree ([`scripts/run_baseline_exploits.py`](../scripts/run_baseline_exploits.py)):

* **E01 — Unauthenticated / Cross-Order Consent (`POST /api/consent/submit`):** Accepts raw integer `order_id` without a caller credential or capability token, permitting arbitrary cancellation or item substitution across orders.
* **E02 — Hardcoded Identity (`"BUYER-PORTAL-VERIFIED"`):** Writes a static buyer string to SQLite and the audit trail without verifying caller key ownership.
* **E03 — Cryptographic Algorithm Downgrade:** `verify_consent_chain` checks `if c.consent_hash not in (recomputed_sha256, recomputed_hmac)`, letting any adversary forge entries using unkeyed SHA-256.
* **E04 — Blank/Null Field Bypass:** Skips hash checks when `canonical_payload` is empty/`None`, skips chain checks when `prev_hash` is empty/`None`, and ignores `GENESIS_HASH` linkage on entry `0`.
* **E05 — Database Column Mutation Skew:** Hashes only `c.canonical_payload` without comparing parsed fields against SQLite columns (`choice`, `displayed_text`, `locale`, `swapped_sku`, `swapped_amount`).
* **E06 — Reconciler Ignores Remaining Balance:** Checks only authorization `status`, ignoring `expected_remaining` (`MockPayPalGateway` originally synthesized `remaining_amount`, which real PayPal `GET /v2/payments/authorizations/{id}` omits).
* **E07 — Fail-Open Settlement & Arbitrary Swaps:** Marks items `SHIPPED` on partial-capture reconciliation failure (`reconciler_verified=False`), commits `COMPLETED` before validating `SWAP` captures, and accepts rogue `swapped_sku` strings up to a `$28.00` fallback cap.
* **E08 — Missing Terminal State Guards:** Allows `VOIDED` or `COMPLETED` orders to re-invoke `/authorize` or append post-terminal `WAIT` consent records.
* **E09 — Binary Float Drift & 1-Cent Slop:** Persists currency as `Float` and tolerates `abs(live - expected) <= 0.01`, accepting `$10.01` vs. `$10.00` and misrounding fractional carts (`3 * 0.335`).
* **E10 — SPA Path Traversal:** Joins user paths with `os.path.join(FRONTEND_DIST, full_path)`, leaking arbitrary workspace files via `/%2e%2e/%2e%2e/README.md` when `frontend/dist` is mounted.

---

## 1. Symbolic & Bounded Verification (`formal/`)

[`results/formal_verification.json`](../results/formal_verification.json) records the full Dolev-Yao and bounded SMT checks:

1. **Unprotected Baseline (`formal/naive_split_capture.spthy`):** Models standard CaaS deferred split-capture in `Tamarin Prover 1.12.0` (`1.07s`, well-formed). Reachability holds (`exec_baseline_capture`, `8` steps), while all four security lemmas (`P1_no_unconsented_swap_fails`, `P2_reauth_exclusivity_fails`, `P3_ftc_tier2_optin_fails`, `P4_tail_truncation_fails`) falsify automatically in `7, 16, 5, 6` steps.
2. **Hardened Protocol (`formal/split_link.spthy`):** Models disjoint key domains (`Register_Buyer_Key`, `Register_Merchant_Key`), buyer-signed Merkle cart commitments (`AuthCommit`), single-hop Epoch-0 `/reauthorize` chaining (`h_reauth1 = h(<'REAUTH', h_reauth0, auth0, ~auth1>)`), FTC Tier-1 (`<= 30d` opt-out) vs. Tier-2 (`> 30d` or Round-2 opt-in) branches, and counter-signed witness checkpoints (`STH_k`). Tamarin proves three honest execution traces (`25, 9, 13` steps) and verifies `P1–P4` (`111, 11, 77, 12` steps, `17.35s`) under ideal cryptography, one delayed SKU, one `/reauthorize` transition, `not(MerchantKeyLeaked(M))` on `P4`, and `RetiredAuthCannotBeUsed`.
3. **Restriction Ablation ([`scripts/run_formal_checks.py`](../scripts/run_formal_checks.py)):** Re-proving `split_link.spthy` with `RetiredAuthCannotBeUsed` removed leaves `P1`, `P3`, and `P4` verified (`153, 113, 12` steps) while **`P2_reauth_exclusivity` falsifies in `9` steps** (`29.69s`), confirming that `P2` relies directly on this trace restriction because `!AuthHandle` is persistent.
4. **Bounded SMT Checker (`formal/z3_protocol_check.py`):** Encodes transitions over `STEPS = 6` (`CAP_CENTS = 9000`, `ITEM2_CENTS = 3000`, epochs `0..2`, clock `1..100`). `Baseline-CaaS` produces `5/5 sat` counterexamples (`16.48–20.68 ms`); `Split-Link` yields `5/5 unsat` (`23.86–25.60 ms`) within the finite `6`-step bound.

### Defects Exposed Before Finalizing Runtime Code
* **PKI Role-Key Confusion (`Tamarin`):** A single `!Ltk($Agent, ~sk)` key table let `Reveal_Merchant_Key($M)` instantiate `$B = $M` (`P1`/`P3` falsified in `16` steps). Disjoint key domains and runtime `pk_B != pk_M` enforcement closed this class.
* **Post-Settlement Notice Desync (`Z3`):** Early transition guards permitted `ACT_NOTICE` / `ACT_REAUTH` after item settlement (`sat` on `P1–P3`). Adding non-terminal item/order checks fixed both the Z3 model (`5/5 unsat`) and FastAPI routes (`409 Conflict`).

---

## 2. Cryptographic Core & Minor-Unit Ledger (`backend/protocol/`, `backend/`)

* **[`backend/protocol/money.py`](../backend/protocol/money.py):** Exact integer minor-unit (`*_cents`) math rejecting non-finite numbers and sub-cent values (`0.335`), enforcing `captured_cents + held_cents + voided_cents == total_cents` with `0`-cent tolerance.
* **[`backend/protocol/merkle.py`](../backend/protocol/merkle.py):** Domain-separated `SPLITLINK_LEAF_V1` / `SPLITLINK_NODE_V1` SHA-256 Cart Merkle tree (`CartMerkleTree`) with deterministic leaf sorting and inclusion verification.
* **[`backend/protocol/receipts.py`](../backend/protocol/receipts.py):** Domain-separated Ed25519 signatures (`SPLITLINK_INIT_V1`, `SPLITLINK_REAUTH_V1`, `SPLITLINK_NOTICE_V1`, `SPLITLINK_CONSENT_V1`, `SPLITLINK_CHAIN_V1`, `SPLITLINK_STH_V1`) enforcing `pk_B != pk_M` key separation.
* **[`backend/protocol/state_machine.py`](../backend/protocol/state_machine.py):** Acyclic order transition guards, terminal item (`SHIPPED`/`CANCELLED`) notice guards, server-authoritative catalog swaps (`SKU-SWAP-01` = `2500c`, `SKU-SWAP-02` = `2800c`), and FTC `16 CFR Part 435` Tier-1 (`round=1`, definite, `1..30d`) vs. Tier-2 (`round>=2`, indefinite, or `>30d`) classification.
* **[`backend/gateway/mock_gateway.py`](../backend/gateway/mock_gateway.py) & [`backend/reconciler.py`](../backend/reconciler.py):** `get_authorization` omits `remaining_amount` to match [`evidence/paypal-sandbox-run.json`](../evidence/paypal-sandbox-run.json), `/reauthorize` retires prior handles monotonically, and reconciliation computes `gross - SUM(captures)`.
* **[`backend/ai/`](../backend/ai/):** Notice extraction operates outside the Trusted Computing Base; deterministic filters ([`backend/ai/validator.py`](../backend/ai/validator.py)) reject Unicode digits (`Nd`) and currency symbols (`Sc`), and outputs trigger zero gateway calls.

---

## 3. Split-Phase Concurrency & Crash Recovery (`backend/gateway/intent_runner.py`, `backend/main.py`)

External gateway calls run outside SQLite write locks via `SplitPhaseCoordinator`:
1. **Phase A (`BEGIN IMMEDIATE`):** Validates order/item state, consumes one-time consent capabilities (`ConsentCapabilityModel`), and records a durable `PENDING` `GatewayIntentModel`. Releases lock in `< 5 ms`.
2. **Phase B (Lock-Free RPC + Reconciler):** Invokes `PayPal` / `MockPayPalGateway` and reconciles exact cents. Network timeouts move the intent to `UNKNOWN` (`504 Gateway Timeout`), blocking concurrent mutations with `409 Conflict` until `POST /api/orders/{id}/recover-intents` reconciles live gateway state.
3. **Phase C (`BEGIN IMMEDIATE`):** Commits monetary changes atomically, appends the Ed25519 consent record, and returns a counter-signed witness checkpoint `STH_k`.
4. **SPA Path Containment:** `Path.resolve().is_relative_to` enforces `403` containment against `CWE-22` path traversal.

---

## 4. Offline Arbitration, Conformance Fuzzing & Audit Fixes (`v1.1`)

* **Zero-Trust Offline Arbitrator ([`backend/protocol/arbitrator.py`](../backend/protocol/arbitrator.py), [`scripts/verify_dispute.py`](../scripts/verify_dispute.py)):** Verifies exported merchant bundles solely against `(pk_M, pk_B, Bundle, STH_k)` without database or server access (`exit 0` valid, `exit 1` tamper/truncation/equivocation, `exit 2` I/O error).
  * During `Hypothesis RuleBasedStateMachine` fuzzing (`tests/protocol/test_hypothesis_conformance.py`), an execution where Notice `N2` (`delay_round=2`) superseded `N1` (`delay_round=1`) surfaced an overly strict arbitrator check rejecting superseded `N1` (`FTC_TIER2_MISSING_OPT_IN`). Updating [`arbitrator.py`](../backend/protocol/arbitrator.py#L311-L335) to check the highest `delay_round` notice per item resolved the discrepancy (`test_arbitrator_handles_superseded_multiround_notices`).
* **Post-Freeze Corrections (`v1.1` on `verification` / `main`):**
  1. **Wall-Clock Injection Fix:** `create_order` in [`backend/main.py`](../backend/main.py#L258-L335) now injects `Depends(get_current_date)` rather than reading `datetime.now(timezone.utc)`, eliminating post-Dec 2026 date drift (`test_clock_injection_resists_future_wall_clock`; full suite **`112 passed`**, `0` failed, `0` skipped).
  2. **Authenticated Attack-and-Control Probes:** [`tests/protocol/test_authenticated_exploits.py`](../tests/protocol/test_authenticated_exploits.py) supplements baseline exploit scripts ([`VERIFICATION.md`](VERIFICATION.md)) with `7` schema-aligned authenticated probes paired with `200`/`True` positive controls across `E01–E10`.
  3. **5-Repetition Lock Contention Ablation:** [`scripts/run_concurrency_eval.py`](../scripts/run_concurrency_eval.py) records mean and standard deviation across `5` runs (`11.01x ± 1.25x` at `200 ms, N=16`; SQLite hold `216.18 ms -> 3.16 ms`), `8/8` `Barrier(2/4/8/16)` races (`0` conservation errors), and `6/6` fail-closed fault tests.
  4. **306-Episode Hypothesis Run:** [`results/conformance_pbt.json`](../results/conformance_pbt.json) records `6,626` state transitions (`319` rejected probes, `2,174` offline arbitrations, **`0` violations** in `46.34s`).
