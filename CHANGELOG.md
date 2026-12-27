# Changes after the submitted revision

- The research profile requires a merchant identity, an API credential and an independently generated buyer key. The original demo remains opt-in.
- Recovery distinguishes a confirmed unsent request from an unknown outcome. The restart tests check both reservations and uncertain captures.
- The event stream records committed changes. A separate checker and a local buyer client exercise the order lifecycle.
- The dispute CLI distinguishes witnessed verification from internal consistency. Checks validate order references, capture identifiers, cart values and authorization lineage.
- Three settlement theories extend the original formal study. The new records and timing samples are under [results/research](results/research/).

The [protocol](docs/PROTOCOL_SPEC.md) and [evaluation report](docs/REPORT.md) describe the scope of the changes.
