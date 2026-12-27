# Settlement models

Run `make formal` with `tamarin-prover` and `maude` on PATH. The Python environment provides Z3. Each Tamarin process has a 420-second limit and a 180-second derivation check. Any well-formedness warning fails verification.

| Theory | Purpose | Expected result |
|---|---|---|
| [Naive](naive_split_capture.spthy) | Negative control | Four counterexamples and one reachable trace |
| [Reference](split_link.spthy) | Includes the retired-handle restriction | Four universal properties and three witnesses |
| Reference with that restriction omitted | Sensitivity control generated in a temporary directory | P2 falsified |
| [Linear settlement authority](variants/SplitLinkSettlement.spthy) | Keep the historical handle and consume the active settlement fact | Five universal properties and four witnesses |
| [Per-item slots](variants/SplitLinkSlots.spthy) | Transfer each item's spent state through rotation | Five universal properties and four witnesses |
| [Two rotations](variants/TwoRotations.spthy) | Project onto two items and up to two rotations | Two universal properties and one witness |

The two larger variants separate authority to settle from references to historical handles. They retain other model assumptions. P4 is a correspondence property under those assumptions. It does not establish that a merchant can never present different histories. The smaller projection omits consent and dispute logic.

The [Z3 check](z3_protocol_check.py) uses a six-step bound. The [reference report](../results/research/reference.json) contains the control outcomes. [Variant records](../results/research/variants.json) include hashes of the exact theories checked.
