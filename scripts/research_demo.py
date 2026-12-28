"""Exercise the research profile entirely in process with an isolated SQLite database."""
import argparse
from datetime import date
import json
import os
from pathlib import Path
import platform
import secrets
import tempfile
from time import perf_counter_ns

from client.buyer import Buyer
from monitor.check import check

CART = [dict(sku=sku, name=name, amount=30, quantity=1) for sku, name in
        [("SKU-BEAR-01", "Bearings"), ("SKU-PUMP-02", "Pump"), ("SKU-COAT-03", "Coating Kit")]]


def workflow(client, pk, rotations=2):
    from backend.protocol import verify_dispute_bundle

    def post(path, **kwargs):
        result = client.post(path, **kwargs)
        result.raise_for_status()
        return result.json()

    buyer = Buyer(pk, CART, "2026-12-04")
    order = post("/api/orders/create", json=dict(items=CART, currency="USD", buyer_pubkey=buyer.public))
    route = f"/api/orders/{order['order_id']}/"
    headers = {"X-Buyer-Token": order["buyer_access_token"]}
    signature = buyer.commit(order, post(route + "authorize"))
    post(route + "commit-auth", headers=headers, json={"buyer_auth_sig": signature})
    post(route + "ship-partial")
    if rotations < 1:
        raise ValueError('At least one rotation required')
    for _ in range(rotations):
        latest = post(route + "reauthorize")
    post("/api/supplier/parse-notice", json=dict(order_id=order["order_id"],
         raw_text="Notice regarding Ceramic Coating Kit (SKU-COAT-03). Rescheduled to 2027-01-11."))
    if client.post(route + "fulfill-delayed").status_code != 403:
        raise RuntimeError("Expected a mandatory opt-in")
    ch = post(route + "consent-challenge", headers=headers)
    proposal = buyer.swap(ch, item=2, auth=latest["new_auth_id"], sku="SKU-SWAP-02",
                          name="Alternative Ceramic Coating Set", cents=2800)
    receipt = post("/api/consent/submit", json=proposal)
    witness = [{"sth": receipt["sth"], "sig_m": receipt["sth_sig_m"]}]
    bundle = client.get(route + "evidence").json()
    result = verify_dispute_bundle(pk, buyer.public, bundle, witness)
    if not result.valid or (receipt["captured_cents"], receipt["voided_cents"]) != (8800, 200):
        raise RuntimeError(result.reason)
    events = client.get(route + "trace").json()
    if check(events)["status"] != "complete":
        raise RuntimeError(check(events))
    aliases = {}
    for event in events:
        event["order"] = 1
        for key in ("auth", "previous", "notice"):
            if key in event:
                event[key] = aliases.setdefault(event[key], f"id-{len(aliases)+1}")
    return events


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("build"))
    out = parser.parse_args().out
    out.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory() as d:
        token = secrets.token_urlsafe(36)
        os.environ.update(SPLITLINK_PROFILE="research", SPLITLINK_API_TOKEN=token,
            SPLITLINK_MERCHANT_KEY_SEED=secrets.token_hex(32), DATABASE_URL=f"sqlite:///{d}/demo.db",
            PAYPAL_MODE="mock", AUTO_SEED_DEMO_DATA="false", ACTIVE_LLM_PROVIDER="mock",
            GROQ_API_KEY="", GEMINI_API_KEY="", ANTHROPIC_API_KEY="", USE_MOCK_PAYPAL="true")
        from fastapi.testclient import TestClient
        from backend.evidence import get_merchant_keypair
        from backend.main import app, get_current_date
        app.dependency_overrides[get_current_date] = lambda: date(2026, 12, 2)
        with TestClient(app, headers={"Authorization": "Bearer " + token}) as client:
            trace = workflow(client, get_merchant_keypair()[1])
    (out / "settlement.json").write_text(json.dumps(trace, indent=2) + "\n")
    for _ in range(500):
        check(trace)
    samples = []
    for _ in range(10000):
        start = perf_counter_ns()
        verdict = check(trace)
        samples.append(perf_counter_ns() - start)
        if verdict["status"] != "complete":
            raise RuntimeError(verdict)
    samples.sort()
    report = dict(python=platform.python_version(), platform=platform.system(), cpu=platform.machine(),
                  events=len(trace), warmup=500, trials=len(samples), timer="perf_counter_ns",
                  check_only_us={f"p{p}": samples[len(samples)*p//100-1]/1000 for p in (50, 95, 99)})
    (out / "monitor.json").write_text(json.dumps(report, indent=2) + "\n")
    print(report)


if __name__ == "__main__":
    main()
