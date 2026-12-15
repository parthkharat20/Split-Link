# `Split-Link`: Formal Verification and Conformance of Delegated Dynamic Linking for Deferred Split-Capture Commerce

**Author:** Parth Bhagwat Kharat (B.E. Computer Engineering, Savitribai Phule Pune University)  
**Target Code & Releases:** `v1-split-link-freeze` (initial freeze `82b5abe`, intact) -> `v1.1` (`verification` / `main`, [`https://github.com/parthkharat20/Split-Link`](https://github.com/parthkharat20/Split-Link))  
**Related Audit Ledger:** [`VERIFICATION.md`](VERIFICATION.md)  
**Scope Boundary:** Protocol, formal verification, and systems security study strictly isolated from `paygate-bench` (AI prompt-injection benchmark).

---

## Abstract

Deferred split-shipment e-commerce creates a three-way structural mismatch across EU payment authentication principles (`PSD2 RTS Article 5`, domain motivation), US deferred-shipping consumer protection rules (`FTC 16 CFR Part 435`, domain motivation), and standard Payment Service Provider (`PSP`) APIs (`PayPal REST v2`). A buyer approves one coarse checkout authorization hold (e.g., `$90.00`), after which an asynchronous merchant partially settles in-stock items (`$60.00`), substitutes out-of-stock SKUs (`$28.00`), rotates expiring authorization handles via `/reauthorize` (`auth_0 -> auth_1`), and enforces asymmetric delay deadlines (`<= 30` days initial definite delay opt-out vs. `> 30` days, indefinite, or secondary-round mandatory opt-in). Recorded PayPal REST v2 Sandbox traces ([`evidence/paypal-sandbox-run.json`](../evidence/paypal-sandbox-run.json)) confirm that `GET` authorization payloads return gross amount (`"90.00"`), coarse status, and a `rel: "reauthorize"` link while omitting `remaining_amount`, SKU-level bindings, and buyer re-consent proofs.

Using symbolic Dolev-Yao verification (**Tamarin Prover 1.12.0**), bounded SMT checking (**Z3 5.4.1**), and executable attack suites against frozen baseline tag `v0-hackathon` ([`results/baseline.json`](../results/baseline.json)), we examine how unhardened Commerce-as-a-Service (`CaaS`) flows fail across item-substitution integrity (`P1`), reauthorization lineage (`P2`), FTC Tier-2 opt-in rules (`P3`), dispute log non-equivocation (`P4`), and monetary conservation (`P5`). We design and formalize **`Split-Link`**, combining buyer-signed minor-unit Cart Merkle roots (`H_cart`), monotonic `/reauthorize` hash lineage (`h_r`), acyclic minor-unit state machines, bilateral merchant/buyer `Ed25519` witness checkpoints (`STH_k`), and split-phase SQLite `BEGIN IMMEDIATE` reservation locks (`GatewayIntent`). Across reproduced verification runs (`v1.1`, `2026-12-15`), `Split-Link` verifies `3/3` executability traces and `4/4` safety lemmas (`111`, `11`, `77`, `12` steps) in Tamarin under stated assumptions (including `RetiredAuthCannotBeUsed`), yields `5/5 unsat` within Z3's finite `6`-step horizon, passes `7/7` targeted authenticated attack-and-control checks (`112 passed` full `pytest` suite), maintains `0` conservation errors across `8` `Barrier(2/4/8/16)` races and `6` fault-injection scenarios (`11.01x +/- 1.25x` mean 5-repetition speedup at `200 ms` simulated RTT), and exhibits `0` violations across `306` `Hypothesis` stateful conformance episodes (`6,626` transitions).

---

## 1. Empirical Grounding & Domain Motivation

### 1.1 Observed Gateway Semantics ([`evidence/paypal-sandbox-run.json`](../evidence/paypal-sandbox-run.json))
Inspection of recorded PayPal REST v2 Sandbox traces ([`evidence/paypal-sandbox-run.json`](../evidence/paypal-sandbox-run.json), `auth_id: 2132789866529943B`, order `7U891083XF6499917`, created `2026-11-10T08:24:56Z`, expiry `2026-12-09T08:24:56Z`, plus `4XB76663P4018954X`) establishes:

1. **Gross Hold Visibility Only:** `GET /v2/payments/authorizations/{id}` reports gross `amount` (`"90.00"` USD), `status` (`CREATED`, `CAPTURED`, `VOIDED`), `expiration_time` (`29` days), and HATEOAS `links` (including `rel: "reauthorize"`), omitting `remaining_amount` and SKU/consent bindings.
2. **Final-Capture Residual Forfeiture:** Settling a reduced replacement (`$28.00` out of a `$30.00` remaining hold with `final_capture=true`) transitions `status` to `CAPTURED` while releasing the `$2.00` margin, requiring exact `gross - SUM(settled_captures)` accounting rather than assuming `captured == gross`.
3. **Documented `/reauthorize` Handle Rotation:** Per PayPal Payments v2 REST API rules (`POST /v2/payments/authorizations/{authorization_id}/reauthorize`), reauthorizing an eligible hold after its `3`-day honor period mints a new authorization ID (`auth_1 != auth_0`). *(Because the archived Nov 10 sandbox JSON records HATEOAS `rel: "reauthorize"` links rather than an executed `/reauthorize` call, handle-rotation behavior is modeled in `MockPayPalGateway` from documented API semantics rather than a live `/reauthorize` response trace.)*

### 1.2 Regulatory Design Motivation (Non-Compliance Claims)
* **EU PSD2 RTS Article 5 (*Commission Delegated Regulation (EU) 2018/389*, Dynamic Linking):** Remote electronic payment authentication codes must dynamically bind to a specific transaction amount and payee; altering either invalidates the authentication code.
* **US FTC `16 CFR Part 435` (*Mail, Internet, or Telephone Order Merchandise Rule*):** Models two post-checkout delay consent regimes:
  * **Tier 1 (`OPT_OUT_ELIGIBLE`):** Initial delay notice (`round = 1`) with a definite revised ship date `<= 30` days beyond the promised date; silence past notice deadline `T_dead` may continue the order.
  * **Tier 2 (`OPT_IN_MANDATORY`):** Delays `> 30` days, indefinite ship estimates, or secondary delay notices (`round >= 2`); silence cannot authorize continuation or settlement without explicit buyer opt-in prior to expiration, otherwise forcing cancellation/voiding.

*(PSD2 and FTC rules serve strictly as domain motivation for formal properties; this project claims neither legal compliance nor formal regulatory certification.)*

---

## 2. Threat Model & Adversarial Capabilities

Specified in [`PROTOCOL_SPEC.md`](PROTOCOL_SPEC.md) across four principals and an untrusted parsing boundary:

![Split-Link Trust Boundaries and Protocol Architecture](figures/architecture_trust_boundaries.png)

* **Buyer ($B$):** Holds `Ed25519` signing key `sk_B` (disjoint from merchant keys: `pk_B != pk_M`) and locally stores counter-signed witness checkpoints (`STH_k`). Unauthenticated or out-of-bounds inputs are rejected at HTTP entrypoints.
* **Merchant ($M$, Compromisable Post-Checkout):** Controls FastAPI endpoints and SQLite ledger storage post-checkout. Under `Reveal_Merchant_Key($M)` in Tamarin, an adversary holding `sk_M` may replay stale handles, inject unconsented swaps, forge notices, race concurrent calls, or truncate database rows prior to dispute representment.
* **Payment Provider ($P$):** Honest-but-semantic-blind ledger enforcing currency conservation (`sum(captures) <= total_cents`), `PayPal-Request-Id` idempotency, and handle retirement on `/reauthorize`.
* **Dolev-Yao Network Adversary ($\mathcal{A}$):** Intercepts, reorders, drops, delays, or replays network traffic and injects mid-RPC timeouts between $P$ execution and $M$ database commits.
* **AI Extraction Layer ($\mathcal{U}$, Outside TCB):** Notice parser ([`backend/ai/`](../backend/ai/)) operates outside the trusted boundary; deterministic checks ([`backend/ai/validator.py`](../backend/ai/validator.py)) enforce digit, URL, and currency filters and trigger zero gateway calls.

---

## 3. Related Work & Positioning

| Reference | Domain & Method | Distinction Relative to `Split-Link` |
| :--- | :--- | :--- |
| **Basin, Hofmeier, Sasse, Toro-Pozo (`FM 2024`, LNCS 14933, pp. 29–51, [DOI](https://doi.org/10.1007/978-3-031-71162-6_2))** | *Getting Chip Card Payments Right*: EMV C8 kernel formalized in Tamarin. | Analyzes physical POS/EMV card protocols; omits post-checkout partial captures, `/reauthorize` chains, and delay consent tiers. |
| **Fett, Küsters, Schmitz (`ACM CCS 2016`)** | *A Comprehensive Formal Security Analysis of OAuth 2.0*: Dolev-Yao web model for redirect/mix-up flaws. | Targets federated identity/authorization redirects rather than split-capture monetary ledgers and bilateral witness checkpoints. |
| **Modesti, Freitas, Shotomiwa, Almehrej (*Cyber Security and Applications*, Vol. 3, 2025, [arXiv:2003.12776](https://arxiv.org/abs/2003.12776))** | *Security Analysis of the Open Banking Account and Transaction API Protocol* (ProVerif / OFMC). | Models PSD2/Open Banking account-access authentication; does not cover deferred split captures, item swaps, or FTC delay rules. |
| **Coppola, Camurati, Anliker, Hofmeier, Schaller, Basin, Capkun (`USENIX Security '24`, pp. 4553–4569, [USENIX](https://www.usenix.org/conference/usenixsecurity24/presentation/coppola))** | *PURE: Payments with UWB RElay-protection*: Tamarin-verified UWB proximity payment defense. | Protects contactless physical-layer EMV relays rather than multi-week server-mediated deferred shipping workflows. |
| **Wang, Chen, Wang, Qadeer (`IEEE S&P 2011`); Chen, Xing, Qin, Liao, Wang, Chen, Zou (`USENIX Security '19`); Anwar, Hussain, Raza (`USENIX Security '24`)** | *How to Shop for Free Online*; *Devils in the Guidance*; *In Wallet We Trust*: Empirical CaaS, documentation-gap, and digital wallet bypasses. | Establish practical merchant-PSP state desync and integration bugs motivating formally checked state machines. |
| **Jiang, Yu, Chang, Jangid, Niu, Wang, Zhang ([`arXiv:2609.00060`](https://arxiv.org/abs/2609.00060), 2026)** | *A Formal Analysis of Agent Payment Protocols*: Tamarin study of `x402`, `MPP`, `ACP`, `AP2` (`86` cases). | Models single-checkout agent flows without multi-round deferred delay consent deadlines or bilateral `STH_k` tail-truncation proofs. |
| **Kodathala, Pollishetty, Cargill ([`arXiv:2610.21063`](https://arxiv.org/abs/2610.21063), 2026)** | *Approve What, Exactly?*: `ASU` (`53` Tamarin lemmas binding WebAuthn approvals to single actions). | Focuses on single-step effect binding rather than `/reauthorize` handle rotation and split-phase database locking. |

---

## 4. `Split-Link` Protocol Architecture

```mermaid
sequenceDiagram
    participant B as Buyer (sk_B, pk_B)
    participant M as Merchant FastAPI + SQLite WAL
    participant P as PSP (PayPal v2 Model)
    participant A as Offline Arbitrator

    B->>M: Create Order (integer cents -> H_cart = MerkleRoot)
    M->>P: Authorize Hold (auth_0, total_cents, epoch 0)
    B->>M: Sign AuthCommit (order_ref, auth_0, H_cart, pk_B != pk_M)
    Note over M,P: Split-Phase Intent (Phase A <5ms -> Phase B RPC -> Phase C Commit)
    M->>P: Capture In-Stock Subset (final_capture=false)
    M->>P: POST /reauthorize (auth_0 -> auth_1, h_1 = H(h_0|auth_0|auth_1|rem))
    M->>B: Signed Delay Notice N_{i,r} + One-Time Capability Nonce
    B->>M: ConsentPayload_k + Ed25519 sig_B (SWAP/WAIT/CANCEL)
    M-->>B: Counter-Signed Bilateral Checkpoint STH_k = Sign(sk_M, head_k, balances)
    B->>A: Exported Bundle + STH_k -> verify_dispute_bundle(pk_M, pk_B, Bundle, STH_k)
```

Five mechanisms enforce properties `P1–P5`:
1. **Checkout Cart Merkle Root (`P1`):** [`backend/protocol/merkle.py`](../backend/protocol/merkle.py) constructs domain-separated `SPLITLINK_LEAF_V1` / `SPLITLINK_NODE_V1` SHA-256 commitments over integer minor-unit cart items (`cents`). Buyer `AuthCommit` signs `order_ref`, `auth_0`, `H_cart`, `total_cents`, `promised_ship_ts`, and disjoint role keys (`pk_B != pk_M`).
2. **Monotonic Reauthorization Chain (`P2`):** Each `/reauthorize` rotation records `h_r = H("SPLITLINK_REAUTH_V1" || h_{r-1} || auth_{r-1} || auth_r || remaining_cents)` in `ReauthEpochModel` and marks `auth_{r-1}` retired.
3. **FTC Temporal & Non-Terminal State Rules (`P3`):** [`backend/protocol/state_machine.py`](../backend/protocol/state_machine.py) enforces acyclic order transitions (`COMPLETED`/`VOIDED` reject mutations), blocks notices on `SHIPPED`/`CANCELLED` items, restricts swaps to catalog entries, and injects [`backend/clock.py`](../backend/clock.py) into both `create_order` (`v1.1` fix) and delay evaluation.
4. **Dual-Signed Hash Chain & Witness Checkpoints (`P4`):** Every consent update consumes a single-use hashed capability inside `BEGIN IMMEDIATE`, validates buyer `Ed25519` signatures against all ORM columns ([`backend/evidence.py`](../backend/evidence.py)), extends `c_k`, and issues merchant counter-signed `STH_k` checked offline by [`scripts/verify_dispute.py`](../scripts/verify_dispute.py).
5. **Split-Phase `GatewayIntent` Locking (`P5`):** [`backend/gateway/intent_runner.py`](../backend/gateway/intent_runner.py) separates short Phase A `BEGIN IMMEDIATE` reservation, lock-free Phase B RPC + `PaymentReconciler` verification (`0`-cent integer tolerance), and atomic Phase C commit preserving `captured + held + voided == total_cents`.

---

## 5. Formal Verification & Defects Found

### 5.1 Symbolic Tamarin (`1.12.0`) & Bounded SMT (`Z3 5.4.1`) Results
Archived in [`results/formal_verification.json`](../results/formal_verification.json):

| Verifier & Theory | Scope & Conditions | Outcome & Step Counts |
| :--- | :--- | :--- |
| **Tamarin `1.12.0`** ([`naive_split_capture.spthy`](../formal/naive_split_capture.spthy)) | Unbounded Dolev-Yao (`1.07s`, `wf_ok=True`) | `exec_baseline_capture`: `verified` (`8` steps); **`P1–P4`: `4/4` `falsified`** (`7`, `16`, `5`, `6` steps). |
| **Tamarin `1.12.0`** ([`split_link.spthy`](../formal/split_link.spthy)) | Unbounded Dolev-Yao under `Reveal_Merchant_Key`, 1 delayed SKU, 1 reauth hop (`E0->E1`), `RetiredAuthCannotBeUsed` (`17.35s`, `wf_ok=True`) | `3/3` `exists-trace` (`25`, `9`, `13` steps) `verified`; **`P1–P4`: `4/4` `all-traces` `verified`** (`111`, `11`, `77`, `12` steps; `P4` assumes `not(MerchantKeyLeaked)`). |
| **Tamarin Restriction Ablation** (`split_link.spthy` without `RetiredAuthCannotBeUsed`) | Tests whether `P2` relies on model-level trace restriction (`29.69s`) | **`P2_reauth_exclusivity` `falsified` (`9` steps)** because `!AuthHandle` is persistent; `P1` (`153`), `P3` (`113`), `P4` (`12`) stay `verified`. |
| **Z3 `5.4.1`** ([`z3_protocol_check.py`](../formal/z3_protocol_check.py)) | Finite bounded horizon `STEPS=6` (`3` items summing to `9000` cents, epochs `0..2`, clock `1..100`) | `Baseline-CaaS`: **`5/5` `sat`** counterexamples; `Split-Link`: **`5/5` `unsat`** (exhaustive check **within `STEPS=6`**, not unbounded). |

![Tamarin Proof Steps and Restriction Dependency](figures/formal_verification_summary.png)

### 5.2 Three Defects Caught During Modeling & Fuzzing
1. **PKI Role-Key Confusion (`Tamarin`):** Initial `split_link.spthy` used one shared `!Ltk($Agent, ~sk)` registry. Tamarin falsified `P1` and `P3` in `16` steps via `Reveal_Merchant_Key($M)` because the adversary instantiated `$B = $M`. Separating `Register_Buyer_Key`/`Register_Merchant_Key` and enforcing `pk_B != pk_M` in `POST /api/orders/create` (`400`) and `verify_dispute_bundle` (`PKI_KEY_CONFUSION`) eliminated this bug class ([`test_protocol_core.py`](../tests/protocol/test_protocol_core.py#L74-L100)).
2. **Post-Settlement Notice Desynchronization (`Z3 STEPS=6`):** Early unguarded transitions allowed `ACT_NOTICE` / `ACT_REAUTH` after item 2 had settled (`sat` on `P1–P3`). Enforcing `Not(item2_settled[t])` in Z3 and HTTP `409` terminal guards fixed both model (`5/5 unsat`) and runtime endpoints.
3. **Superseded Multi-Round Delay Arbitration (`Hypothesis`):** Stateful fuzzing surfaced a valid execution where Notice `N2` (`delay_round=2`) superseded `N1` (`delay_round=1`) before buyer consent (`SWAP` bound to `H(N2)`). The early arbitrator erroneously demanded consent on superseded `N1` (`FTC_TIER2_MISSING_OPT_IN`); updating [`arbitrator.py`](../backend/protocol/arbitrator.py#L311-L335) to check the highest `delay_round` per `item_idx` fixed the issue ([`test_arbitrator_handles_superseded_multiround_notices`](../tests/protocol/test_protocol_core.py#L389-L449)).

---

## 6. Empirical Evaluation

### 6.1 Baseline Exploit Audit (`v0-hackathon` vs. `Split-Link` & Authenticated Probes)
Executing [`scripts/run_baseline_exploits.py`](../scripts/run_baseline_exploits.py) against detached worktrees yielded **`10/10 EXPLOITED`** on `v0-hackathon` ([`results/baseline.json`](../results/baseline.json)) and **`10/10 BLOCKED`** on `Split-Link` ([`results/split_link_exploits.json`](../results/split_link_exploits.json)). Auditing why each baseline script failed on `Split-Link` ([`VERIFICATION.md`](VERIFICATION.md#L48-L65)) showed:
* **`defence-specific` (`4` + partial `2`):** `E01` (`401` unauth BOLA), `E04` (blank payload rejection), `E07` Part A (`502` ghost capture fail-closed), `E09` Part A (`0`-cent slop `1001c != 1000c`), and `E10` (`403` CWE-22 traversal).
* **`incidental` / masked (`E02, E03, E05, E06, E07` Part B, `E08`):** Blocked at perimeter `401` (missing `capability_token`), blocked by legacy helper missing `seq` before checking Ed25519/columns, tested synthetic dict field `remaining_amount` instead of a real capture, or stopped at `E07` Part A before Part B ran.
* **Fix (`v1.1`):** [`tests/protocol/test_authenticated_exploits.py`](../tests/protocol/test_authenticated_exploits.py) adds **`7` authenticated / schema-aligned attack-and-control tests (`E01–E10`)** using genuine tokens, valid signatures, Split-Link payloads, real `$5.00` captures, and post-partial FSM mutations paired with legitimate `200`/`True` positive controls (`7/7 passed`).

### 6.2 Concurrency Races, 5-Repetition Lock Ablation & Fault Injection
Measured in isolated SQLite WAL DBs via [`scripts/run_concurrency_eval.py --reps 5`](../scripts/run_concurrency_eval.py) on Apple M2 (`8` cores, `Python 3.13.4`, [`results/concurrency_crash_eval.json`](../results/concurrency_crash_eval.json)):

![5-Repetition Lock Contention Ablation and Write-Lock Hold Time](figures/lock_ablation.png)

* **Same-Order `Barrier(2/4/8/16)` Races (`8/8` scenarios):** `double_ship_partial_race` and `single_use_capability_swap_race` yield `1` winner (`200 OK`), `N - 1` `400`/`409` conflicts, `0` HTTP `5xx`, and `0` conservation errors.
* **Lock Contention Ablation (`coarse_blocking` vs. `split_phase`, `5` runs per cell):** At `200 ms` simulated `time.sleep` RTT and `N=16`, speedup is **`11.01x +/- 1.25x`** (`4117.19 ms` vs. `378.05 ms` wall time; average lock hold `216.18 ms` vs. `3.16 ms`), and at `100 ms, N=16`, **`8.88x +/- 2.45x`** (`2923.97 ms` vs. `350.91 ms`). Note substantial multi-threaded runtime variance (`+/- 2.45x`) due to OS thread scheduling and Python GIL wakeup timing.
* **Crash & Fault Matrix (`6/6` passed, `0` conservation errors):** Timeouts on `authorize`, `ship-partial`, `reauthorize`, and `consent/submit` (`SWAP`) fail closed with `504` (`UNKNOWN` intent blocking concurrent mutations via `409` until `recover-intents`); `simulate_ghost_capture` aborts `502`; reused `idempotency_key` with altered payload rejects `409`.

### 6.3 Stateful Conformance & Regression Suite (`v1.1`)
* **`Hypothesis` Model-to-Code Conformance ([`results/conformance_pbt.json`](../results/conformance_pbt.json)):** Fixed time-rot in `create_order()` (`Depends(get_current_date)`); **`306` episodes** completed in `46.34s`, executing `6,626` rule transitions (`869` checkouts, `1,684` notices, `577` faults/recoveries, `570` `/reauthorize` hops, `685` signed consents, `632` partial captures, `718` delayed fulfillments, `572` clock jumps, `319` rejected attack probes) and `2,174` offline dispute arbitrations with **`0` violations**.
* **AI Extraction Safety Gate Corpus ([`eval/results.json`](../eval/results.json)):** Cached fixture corpus (`20` notices) recorded `10/10` valid approvals, `10/10` injection blocks, `0` gateway invocations, `0.04 ms` average latency.
* **Pytest Suite (`.venv/bin/pytest -q`):** **`112 passed`** (`0` failed, `0` skipped), including wall-clock drift checks at mocked `2026-10-15` and `2027-03-15` UTC.

---

## 7. Honest Scope Boundaries & Limitations

1. **Symbolic Assumptions & Restriction Dependency:** `split_link.spthy` assumes ideal Dolev-Yao crypto, `1` delayed item branch, `1` `/reauthorize` hop (`E0 -> E1`), `not(MerchantKeyLeaked)` on `P4`, and `RetiredAuthCannotBeUsed` (removing that restriction falsifies `P2` in `9` steps). `Z3` checks apply only within `STEPS=6`.
2. **No Automated Model-to-Code Refinement Link:** While `Hypothesis` fuzzes runtime conformance against a hand-written Python oracle, nothing compiles Tamarin rules directly into Python guards—highlighted by the wall-clock bug discovered on `v1-split-link-freeze` (`Dec 15 UTC`).
3. **Simulated PSP & High-Variance Microbenchmarks:** Concurrency benchmarks use in-process `TestClient` + `MockPayPalGateway` with `time.sleep` delays rather than multi-host WAN sandbox connections over PostgreSQL, and `evidence/paypal-sandbox-run.json` contains HATEOAS `rel: "reauthorize"` links rather than an executed live `/reauthorize` response.
4. **Frontend Signing & Self-Authored Suites:** [`frontend/`](../frontend/) React UI components remain unintegrated with `/consent-challenge` Ed25519 browser signing, and exploit/oracle suites were authored alongside the defense.
