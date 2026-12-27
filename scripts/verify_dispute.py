#!/usr/bin/env python3
"""Verify a Split-Link evidence file against independently pinned keys and checkpoints.

Exit 0 for consistent witnessed records, 1 for rejection, 2 for invalid input,
or 3 when identities or an independent checkpoint are missing.
"""

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.protocol.arbitrator import DisputeVerdict, verify_dispute_bundle  # noqa: E402


def _unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("Duplicate field in evidence")
    return dict(pairs)


def _load_checkpoints(raw: Any) -> List[Dict[str, Any]]:
    if raw is None:
        return []
    if isinstance(raw, list):
        return [dict(item) for item in raw]
    if isinstance(raw, dict):
        if "checkpoints" in raw and isinstance(raw["checkpoints"], list):
            return [dict(item) for item in raw["checkpoints"]]
        if "sth" in raw and "sig_m" in raw:
            return [dict(raw)]
    raise ValueError("Checkpoints JSON must be a list of {'sth': ..., 'sig_m': ...} objects or a single checkpoint")


def arbitrate_files(
    *,
    bundle_path: Path,
    checkpoints_path: Optional[Path] = None,
    pk_merchant: Optional[str] = None,
    pk_buyer: Optional[str] = None,
) -> DisputeVerdict:
    bundle = json.loads(bundle_path.read_text(encoding="utf-8"), object_pairs_hook=_unique)
    if not isinstance(bundle, dict):
        raise ValueError("Expected an evidence object")
    if bool(pk_merchant) != bool(pk_buyer):
        raise ValueError("Supply both independent keys or neither")
    order_meta = bundle.get("order") or {}
    auth_commit = bundle.get("auth_commit") or {}

    pk_m = pk_merchant or order_meta.get("merchant_pubkey") or auth_commit.get("pk_m") or ""
    pk_b = pk_buyer or order_meta.get("buyer_pubkey") or auth_commit.get("pk_b") or ""

    cps: List[Dict[str, Any]] = []
    if checkpoints_path is not None:
        raw_cp = json.loads(checkpoints_path.read_text(encoding="utf-8"), object_pairs_hook=_unique)
        cps = _load_checkpoints(raw_cp)

    result = verify_dispute_bundle(pk_m, pk_b, bundle, cps)
    result.details["identity_source"] = "pinned" if pk_buyer else "bundle"
    if result.valid and not pk_buyer:
        return DisputeVerdict(False, "UNPINNED_IDENTITIES",
                              "Consistent with embedded keys only. Supply independently obtained public keys.",
                              result.checked_consents, result.verified_checkpoints, result.details)
    if result.valid and not result.verified_checkpoints:
        return DisputeVerdict(False, "NO_WITNESS", "Authenticated records, no evidence of log completeness.",
                              result.checked_consents, 0, result.details)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify a Split-Link evidence bundle offline."
    )
    parser.add_argument("--bundle", required=True, help="Path to evidence bundle JSON file.")
    parser.add_argument(
        "--checkpoints",
        default=None,
        help="Optional path to buyer-held witness checkpoints JSON (`STH_k`).",
    )
    parser.add_argument("--pk-merchant", default=None, help="Explicit Merchant Ed25519 public key hex.")
    parser.add_argument("--pk-buyer", default=None, help="Explicit Buyer Ed25519 public key hex.")
    parser.add_argument("--json", action="store_true", help="Print structured JSON verdict.")
    args = parser.parse_args()

    try:
        verdict = arbitrate_files(
            bundle_path=Path(args.bundle),
            checkpoints_path=Path(args.checkpoints) if args.checkpoints else None,
            pk_merchant=args.pk_merchant,
            pk_buyer=args.pk_buyer,
        )
    except (OSError, ValueError, TypeError, AttributeError, RecursionError) as exc:
        if args.json:
            print(json.dumps({"valid": False, "code": "INPUT_ERROR", "reason": str(exc)}, indent=2))
        else:
            print(f"INPUT_ERROR: {exc}", file=sys.stderr)
        return 2

    payload = {
        "valid": verdict.valid,
        "code": verdict.code,
        "reason": verdict.reason,
        "checked_consents": verdict.checked_consents,
        "verified_checkpoints": verdict.verified_checkpoints,
        "details": verdict.details,
    }
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        status = "PASS" if verdict.valid else "REJECT"
        print(
            f"[{status}] {verdict.code}: {verdict.reason} "
            f"(consents={verdict.checked_consents}, checkpoints={verdict.verified_checkpoints})"
        )
    if verdict.code in {"UNPINNED_IDENTITIES", "NO_WITNESS"}:
        return 3
    return 0 if verdict.valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
