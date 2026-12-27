# Security boundaries

Use GitHub private reporting if available, or contact the maintainer privately. Include the revision, operating mode and a minimal synthetic example. Omit private keys, bearer tokens, account details and raw transaction records.

## Operating modes

- **Research** is the default. Ordinary API routes require a bearer token and a configured merchant seed. Supply independent randomly generated values of at least 32 bytes in `SPLITLINK_API_TOKEN` and `SPLITLINK_MERCHANT_KEY_SEED`. The buyer supplies a separate key. Health checks are public. The webhook uses its own provider signature check and rejects mock verification in research mode. Demo fault and evaluation routes are disabled.
- **Demo** requires `SPLITLINK_PROFILE=demo` and `PAYPAL_MODE=mock`. It permits generated buyer credentials, seeded records, the legacy frontend and fault injection. Use only on loopback with synthetic data. The old dashboard cannot sign research consent requests.
- **Sandbox** requires explicit `PAYPAL_MODE=sandbox`, research credentials and provider credentials. The local tests make no sandbox calls. Use separate private storage and never expose demo data or merchant keys through the frontend.

## Limits

A shared API token is appropriate only for a controlled experiment. It provides no tenant separation, user account management or key rotation. The in-process mock loses its memory after restart. The SQLite intent remains durable, so an unknown outcome may require operator review. A provider status alone cannot authorize a retry. The study assumes a single host and SQLite locking.

Retain buyer checkpoints separately. The software cannot verify settlement directly with a bank or prove that a merchant supplied every event. Back up any historical database before migration. The application refuses the legacy floating-point orders schema.

Use `make demo` for the credential-free experiment. Keep secrets, gateway logs and evidence exports outside the repository.
