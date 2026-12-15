# Split-Link Independent Verification & Audit Ledger

This document records the line-by-line formal audit, exploit-suite audit, wall-clock bug diagnosis fixed in `v1.1`, empirical multi-repetition statistics, and external citation verification covering [`AuthHorizon` / `Split-Link`](https://github.com/parthkharat20/Split-Link). Tag `v1-split-link-freeze` (`82b5abe`) remains untouched; all fixes and new probes reside on branch `verification` / release `v1.1`.

---

## 1. Tamarin Symbolic Audit & Restriction Dependency (`Tamarin 1.12.0` / `Maude 3.5.1`)

Logged in [`results/formal_verification.json`](../results/formal_verification.json).

### 1.1 Unprotected Baseline (`formal/naive_split_capture.spthy`, `1.07s`)

| Lemma | Quantifier | Status | Steps | Finding / Trace Meaning |
| :--- | :--- | :--- | :---: | :--- |
| `exec_baseline_capture` | `exists-trace` | `verified` | `8` | Honest baseline execution exists (`Checkout` -> `Naive_Capture`). |
| `P1_no_unconsented_swap_fails` | `all-traces` | `falsified` | `7` | `Naive_Capture` settles arbitrary `settled_sku` with zero buyer signature (`BuyerConsented`). |
| `P2_reauth_exclusivity_fails` | `all-traces` | `falsified` | `16` | `PSP_Reauthorize_Naive` leaves `PSP_Auth(..., auth0, 'OPEN')` active alongside `auth1`, enabling dual-handle settlement after reauth. |
| `P3_ftc_tier2_optin_fails` | `all-traces` | `falsified` | `5` | `Naive_Timeout_OptOut_Capture` accepts `'TIER2_MANDATORY_OPTIN'` without prior `BuyerConsented`. |
| `P4_tail_truncation_fails` | `all-traces` | `falsified` | `6` | `Naive_Dispute_Arbitrator` accepts `'LOG_0'` even after honest `BuyerConsented`. |

### 1.2 Hardened Protocol (`formal/split_link.spthy`, `17.35s`)

| Lemma | Quantifier | Status | Steps | Key Assumptions / Restrictions Required |
| :--- | :--- | :--- | :---: | :--- |
| `exec_honest_swap_after_reauth` | `exists-trace` | `verified` | `25` | Proves non-vacuity of checkout -> `/reauthorize` -> Tier-2 notice -> `SWAP` path without `MerchantKeyLeaked`. |
| `exec_honest_tier1_optout` | `exists-trace` | `verified` | `9` | Proves non-vacuity of Tier-1 (`<=30d`) silent opt-out settlement path. |
| `exec_honest_dispute_arbitration` | `exists-trace` | `verified` | `13` | Proves non-vacuity of `WAIT` consent -> `STH_k` checkpoint -> `Offline_Arbitrator_Verify`. |
| `P1_delegated_dynamic_linking` | `all-traces` | `verified` | `111` | Disjoint buyer/merchant PKI domains (`Register_Buyer_Key` / `Register_Merchant_Key`), trusted `sk_B`, ideal signatures/hashing, `Equality`/`ValidChoice_Res`/`CapChoice_Res`. Holds even under `Reveal_Merchant_Key($M)`. |
| `P2_reauth_exclusivity` | `all-traces` | `verified` | `11` | **Critical restriction dependency:** Because `!AuthHandle` is modeled as a persistent (`!`) fact rather than linearly consumed, `P2` relies directly on `restriction RetiredAuthCannotBeUsed` ([`formal/split_link.spthy#L287-L289`](../formal/split_link.spthy#L287-L289)). |
| `P3_ftc_tier2_optin_required` | `all-traces` | `verified` | `77` | No rule exists permitting Tier-2 settlement without verified buyer `sigB_c`; trusted `sk_B`. Holds under `Reveal_Merchant_Key($M)`. |
| `P4_bilateral_non_equivocation` | `all-traces` | `verified` | `12` | Explicitly assumes `not(Ex M #k. MerchantKeyLeaked(M) @ k & k < a)` and faithful buyer retention of linear `Buyer_WitnessStore`. |

### 1.3 Restriction-Removal Ablation (`restriction_ablation_no_retired_auth`, `29.69s`)

Reproducible check in [`scripts/run_formal_checks.py`](../scripts/run_formal_checks.py) removes `restriction RetiredAuthCannotBeUsed` from `formal/split_link.spthy`:
* `P1_delegated_dynamic_linking`: `verified (153 steps)`
* **`P2_reauth_exclusivity`: `falsified (9 steps)`** — Tamarin immediately reuses `!AuthHandle(..., auth0, ..., 'E0')` after `ChainedReauth` because `!AuthHandle` is persistent.
* `P3_ftc_tier2_optin_required`: `verified (113 steps)`
* `P4_bilateral_non_equivocation`: `verified (12 steps)`

### 1.4 Bounded SMT Bounds (`formal/z3_protocol_check.py`, `Z3 5.4.1`)

* **Fixed Finite Domain:** Horizon `STEPS = 6` transitions; single order of `3` items summing to `CAP_CENTS = 9000` (`ITEM2_CENTS = 3000`); auth epoch integers `0..2`; `delay_days` (`1..60`); symbolic timestamps (`1..100`).
* **Result:** `Baseline-CaaS` returns **`5/5` `sat`** (counterexamples exist); `Split-Link` returns **`5/5` `unsat`**.
* **Meaning:** `unsat` establishes that no counterexample exists in this SMT transition encoding **within `6` steps and the stated finite bounds**—it is a bounded check, not an unbounded proof.

---

## 2. Baseline Exploit Classification (`E01–E10`) & Authenticated Probes

Executing `scripts/run_baseline_exploits.py` reproduces `10/10 EXPLOITED` on `v0-hackathon` and `10/10 BLOCKED` on `HEAD`. However, line-level inspection of [`tests/exploits/test_baseline_exploits.py`](../tests/exploits/test_baseline_exploits.py) against `Split-Link` reveals why each baseline script failed:

| Exploit ID | Baseline `v1` Outcome Classification | Exact Reason Baseline Test Failed on `Split-Link` | Authenticated Control Coverage ([`test_authenticated_exploits.py`](../tests/protocol/test_authenticated_exploits.py)) |
| :--- | :--- | :--- | :--- |
| **`E01`** | **`defence-specific`** | Attack IS unauthenticated consent (`POST /api/consent/submit` rejects `401` missing `capability_token`). | Also rejects cross-order valid token (`order B` token on `order A` -> `401`) while valid `order A` `WAIT` returns `200`. |
| **`E02`** | **`incidental`** | Sent anonymous POST (`401` missing token), never testing `pk_b`/`buyer_id` binding. | Rejects `pk_b == pk_m` (`400`), rejects valid token signed by wrong key `sk_mallory` (`403`), and confirms valid flow writes `ED25519-{pk_b[:12]}` (plus passes `verify_dispute_bundle`). |
| **`E03`** | **`incidental`** | Used legacy helper omitting `seq`; rejected at `'seq' column=1 != payload=None` before Ed25519 check. | Tests schema-aligned Split-Link payload with `buyer_sig=None` + plain SHA-256 (`"Missing buyer Ed25519..."`) vs genuine signed positive control (`True`). |
| **`E04`** | **`defence-specific`** | Directly triggers `missing canonical_payload (blank-field bypass rejected)`. | Verified alongside valid positive control (`True`). |
| **`E05`** | **`incidental`** | Same legacy helper omitting `seq`; rejected before testing ORM field mutation (`choice`/`displayed_text`). | Mutates `choice='CANCEL'` on genuinely signed Split-Link row -> `"Column skew detected ... field 'choice'"`. |
| **`E06`** | **`incidental`** | Poked synthetic `auth["remaining_amount"] = 85.00` without executing a real `$5.00` capture. | Executes real `$5.00` capture (`$85.00` live remaining), confirms `expected_remaining=30.00` fails (`False`) and `expected_remaining=85.00` passes (`True`). |
| **`E07`** | **Part A `defence-specific`; Part B `incidental`/unreached** | Part A (`ghost_capture`) rejects `502` fail-closed at line `282`, aborting before Part B (which also lacked auth). | Authenticated divergent `get_capture` (`$1.00` on `$28.00` SWAP) fails closed `502` (`captured_cents=6000`); authenticated rogue SKU rejects `400`; valid `SKU-SWAP-02` returns `200` (`8800c`). |
| **`E08`** | **`incidental`** | Setup anonymous `CANCEL` failed `401` at line `344`; terminal FSM (`VOIDED`/`COMPLETED`) guards never ran. | Authenticated `VOIDED` and `COMPLETED` orders reject `/consent-challenge`, `/authorize`, `/ship-partial`, `/fulfill-delayed` with `409`; valid `fulfill-delayed` passes `200`. |
| **`E09`** | **Part A `defence-specific`; Part B skipped** | Part A catches 1-cent slop (`1001c != 1000c`) at line `406` before Part B runs. | Re-verifies `0.335` order creation `422` vs valid `$30.00` `200`. |
| **`E10`** | **`defence-specific`** | Runner mounts `frontend/dist` and `/%2e%2e/%2e%2e/README.md` returns `403`. | Verifies `Path.resolve().is_relative_to` traversal (`403`) and `index.html` (`200`). |

---

## 3. Wall-Clock Bug Diagnosis Fixed in `v1.1`

On frozen tag `v1-split-link-freeze`, running `pytest` on `2026-12-15 UTC` failed `3/104` tests:
1. [`backend/main.py`](../backend/main.py) (`create_order`) originally set `promised_ship_at = datetime.now(timezone.utc) + timedelta(days=2)` without injecting `Depends(get_current_date)`.
2. [`tests/protocol/test_runtime_splitlink.py`](../tests/protocol/test_runtime_splitlink.py) hardcoded `date(2026, 12, 2)` and only overrode `get_current_date` *after* calling `/api/orders/create`, while [`SplitLinkConformanceMachine`](../tests/protocol/test_hypothesis_conformance.py#L93) also hardcoded `date(2026, 12, 2)`. Once wall-clock UTC moved past Dec 10–15 2026, `(new_ship_date - promised_ship_at.date())` shrunk to `<= 30` days, converting expected Tier-2 (`OPT_IN_MANDATORY`) notices into Tier-1 (`OPT_OUT_ELIGIBLE`).
3. **Fix in `v1.1`:** `create_order` now injects `current_date: date = Depends(get_current_date)`, runtime tests set `get_current_date` before `create_order`, and `test_clock_injection_resists_future_wall_clock` verifies invariance under mocked `2027-03-15` UTC (`112 passed`, `0` failed, `0` skipped; `306` Hypothesis episodes / `6,626` transitions / `0` violations).

---

## 4. Concurrency Multi-Repetition Variance (`reps=5`)

In-process `TestClient` benchmarks (`MockPayPalGateway` with synthetic `time.sleep` RTT on Apple M2, 8 CPUs, `Python 3.13.4`) measured across `5` runs (`results/concurrency_crash_eval.json`):

| Simulated RTT | Workers (`N`) | Speedup Mean ± SD (`5` runs) | `coarse_blocking` Wall (ms) | `split_phase` Wall (ms) | `coarse` Lock Hold (ms) | `split` Lock Hold (ms) |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `100 ms` | `2` | `2.01x ± 0.07x` | `248.76` | `123.58` | `114.41` | `2.85` |
| `100 ms` | `4` | `4.39x ± 0.30x` | `575.27` | `130.90` | `113.34` | `2.43` |
| `100 ms` | `8` | `7.43x ± 1.01x` | `1403.78` | `191.42` | `115.03` | `1.97` |
| `100 ms` | `16` | `8.88x ± 2.45x` | `2923.97` | `350.91` | `116.13` | `2.05` |
| `200 ms` | `2` | `2.05x ± 0.11x` | `473.34` | `230.93` | `215.95` | `4.92` |
| `200 ms` | `4` | `4.39x ± 0.32x` | `1111.27` | `253.24` | `220.93` | `3.59` |
| `200 ms` | `8` | `7.79x ± 0.31x` | `2270.96` | `291.79` | `217.45` | `2.75` |
| `200 ms` | `16` | **`11.01x ± 1.25x`** | `4117.19` | `378.05` | `216.18` | `3.16` |
