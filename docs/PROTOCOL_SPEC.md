# Order and settlement protocol

## Checkout

The client supplies an ordered USD cart and a buyer public key. The order commits to position, SKU, unit cents, quantity and line cents. The buyer recomputes the root and checks the total, shipping promise, initial authorization and both public keys before signing. Human-readable item names are display metadata. The example assumes a trusted merchant key supplied by the harness.

## Settlement

1. The coordinator acquires the SQLite write lock, checks order state and the request key, then commits a pending reservation.
2. It calls the gateway outside the lock. The reconciler checks the returned resource.
3. A short transaction verifies that the reservation is still pending and commits the ledger change, audit record and observed events together.

A previously settled matching request can return a replay result. A conflicting key or unresolved intent prevents another settlement. A timeout alone leaves the result unknown. The mock can confirm that an individual request never left it. Without that evidence recovery leaves the order locked.

## Delay and replacement

The parser proposes an item and a revised date. The server validates the match and records a signed notice. Under the modeled mandatory tier the current notice needs a buyer decision. The research profile checks the current authorization when fulfilling a delayed item. The single-item replacement path binds the SKU and amount to the signed choice and releases the remainder.

## Evidence

The dispute verifier checks the cart, signed checkout, authorization lineage, notices, buyer receipts, merchant checkpoints and accounting. A retained checkpoint can expose an inconsistent or shortened history through its sequence. A later suffix can be absent without contradicting an older checkpoint. Capture records remain merchant assertions unless checked against an independent processor record.

For every initialized hold, all fields are integer cents and satisfy `captured + held + voided = total`. The [event checker](../monitor/check.py) independently processes a projection of this history. It checks event ordering and settlement consistency. It cannot authenticate the producer or recover missing fields.
