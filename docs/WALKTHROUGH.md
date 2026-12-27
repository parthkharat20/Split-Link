# A $90 order with a $28 substitution

Run `make demo` after [installing the dependencies](../README.md). The [harness](../scripts/research_demo.py) sets the reference date to 2 December 2026, uses an isolated SQLite database and creates new credentials. It normalizes opaque identifiers before saving the trace.

| Event | Buyer or merchant action | Captured | Held | Released |
|---|---|---:|---:|---:|
| 1–2 | Authorize the order and sign checkout | $0 | $90 | $0 |
| 3 | Ship bearings and pump | $60 | $30 | $0 |
| 4–5 | Rotate the remaining authorization twice | $60 | $30 | $0 |
| 6 | Record the delayed coating kit | $60 | $30 | $0 |
| 7 | Sign the catalog replacement | $60 | $30 | $0 |
| 8–9 | Capture $28, release $2 and retain a checkpoint | $88 | $0 | $2 |

A fulfillment attempt between events 6 and 7 receives HTTP 403. There is no committed settlement event for it. The example verifies a separate evidence bundle before disposing of the temporary database.

Inspect the [normalized trace](../examples/settlement.json) with `python -m monitor.check examples/settlement.json`. Exit codes are 0 for complete settlement, 1 for a violation and 2 for an incomplete history. A complete balance alone cannot prove that the supplied history is authentic.

For a separate signed evidence export, use independently obtained public keys and the buyer's own checkpoint file.

```sh
python scripts/verify_dispute.py --bundle order.json --checkpoints witness.json \
  --pk-merchant "$MERCHANT_PUBLIC_KEY" --pk-buyer "$BUYER_PUBLIC_KEY" --json
```

The dispute CLI uses 0 for consistent witnessed records, 1 for rejection, 2 for an input error and 3 when independent keys or a checkpoint are missing. The normalized trace is a different file format.
