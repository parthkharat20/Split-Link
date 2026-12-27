from datetime import date
import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from backend.main import app, get_current_date, get_gateway
from backend.evidence import get_merchant_keypair
from backend.gateway.mock_gateway import MockPayPalGateway
from monitor.check import check
from scripts.research_demo import workflow, CART

def sample():
    return json.loads(Path("examples/settlement.json").read_text())

def test_research_flow(monkeypatch):
    monkeypatch.setenv("SPLITLINK_PROFILE", "research")
    monkeypatch.setenv("SPLITLINK_API_TOKEN", "t" * 32)
    monkeypatch.setenv("SPLITLINK_MERCHANT_KEY_SEED", "")
    gateway = MockPayPalGateway()
    monkeypatch.setitem(app.dependency_overrides, get_gateway, lambda: gateway)
    monkeypatch.setitem(app.dependency_overrides, get_current_date, lambda: date(2026, 12, 2))
    with TestClient(app) as client:
        route = "/api/orders/create"
        assert client.post(route, json={}).status_code == 401
        client.headers["Authorization"] = "Bearer " + "t" * 32
        assert client.post(route, json={}).status_code == 503
        monkeypatch.setenv("SPLITLINK_MERCHANT_KEY_SEED", "k" * 32)
        assert client.post(route, json={"items": CART}).status_code == 422
        assert workflow(client, get_merchant_keypair()[1]) == sample()

@pytest.mark.parametrize("kind,fields", [
    ("checkpoint", {"held": 1}), ("consent", {"notice": "wrong"}),
    ("rotated", {"epoch": 2}), ("capture", {"amount": 0}),
    ("capture", {"amount": True}), ("capture", {"order": 2}),
    ("capture", {"items": [0, 0]}), ("notice", {"requires_consent": 0}),
    ("rotated", {"previous": "other"}), ("consent", {"choice": "WAIT"}),
])
def test_inconsistent_history(kind, fields):
    events = sample()
    next(x for x in events if x["kind"] == kind).update(fields)
    assert check(events)["status"] == "violation"

def test_gap_or_unsettled_is_inconclusive():
    events = sample()
    assert check([])["status"] == "incomplete"
    assert check(events[:-2])["status"] == "incomplete"
    assert check(events[:2] + events[3:])["status"] == "incomplete"
    assert check(events)["status"] == "complete"

def test_stale_authority_and_terminal():
    events = sample()
    events[-2]["auth"] = events[0]["auth"]
    assert check(events)["status"] == "violation"
    events = sample()
    events.append(dict(events[-2], seq=len(events)+1))
    assert check(events)["status"] == "violation"


@pytest.mark.parametrize("stage", ["reserved", "unknown"])
def test_unresolved_order_survives_restart(tmp_path, stage):
    """A fresh process must not infer non-dispatch from an empty mock gateway."""
    import os
    import subprocess
    import sys

    env = dict(os.environ, DATABASE_URL=f"sqlite:///{tmp_path}/orders.db",
               AUTO_SEED_DEMO_DATA="false", ACTIVE_LLM_PROVIDER="mock", STAGE=stage)
    setup = """
import os
from backend.main import app, get_gateway
from fastapi.testclient import TestClient
from backend.gateway.intent_runner import SplitPhaseCoordinator
from backend.database import SessionLocal
from scripts.research_demo import CART
"""
    reserve = """
with TestClient(app) as c:
    created = c.post('/api/orders/create', json={'items':CART, 'currency':'USD'}).json()
    assert created['order_id'] == 1
    assert c.post('/api/orders/1/authorize').status_code == 200
    if os.environ['STAGE'] == 'reserved':
        SplitPhaseCoordinator(SessionLocal).reserve_intent(order_id=1, action='CAPTURE',
            amount_cents=6000, params={}, idempotency_key='order-1', validate_fn=lambda db, o: None)
    else:
        gateway = get_gateway()
        gateway.simulate_ghost_capture = True
        assert c.post('/api/orders/1/ship-partial').status_code == 502
"""
    restart = """
with TestClient(app) as c:
    root = '/api/orders/1/'
    receipt = c.post(root + 'recover-intents').json()
    assert len(receipt['unresolved_intents']) == 1 and not receipt['resolved_intents']
    for action in ['ship-partial', 'reauthorize', 'fulfill-delayed', 'consent-challenge']:
        assert c.post(root + action).status_code == 409, action
    o = c.get('/api/orders/1').json()
    assert (o['held_cents'], o['captured_cents'], o['voided_cents']) == (9000, 0, 0)
    assert all(x['kind'] != 'capture' for x in c.get(root+'trace').json())
"""
    for script in (reserve, restart):
        subprocess.run([sys.executable, "-c", setup + script], env=env, check=True, timeout=45)


def test_unpinned_or_unwitnessed_evidence_is_inconclusive(tmp_path):
    from tests.protocol.test_protocol_core import _build_full_valid_bundle
    from scripts.verify_dispute import arbitrate_files
    pk_m, pk_b, bundle, witness = _build_full_valid_bundle()
    path = tmp_path / "order.json"
    cp = tmp_path / "witness.json"
    path.write_text(json.dumps(bundle))
    cp.write_text(json.dumps(witness))
    assert arbitrate_files(bundle_path=path, checkpoints_path=cp).code == "UNPINNED_IDENTITIES"
    assert arbitrate_files(bundle_path=path, pk_merchant=pk_m, pk_buyer=pk_b).code == "NO_WITNESS"
    assert arbitrate_files(bundle_path=path, checkpoints_path=cp, pk_merchant=pk_m, pk_buyer=pk_b).valid
    path.write_text('{"order": {}, "order": {}}')
    with pytest.raises(ValueError):
        arbitrate_files(bundle_path=path, checkpoints_path=cp, pk_merchant=pk_m, pk_buyer=pk_b)


@pytest.mark.parametrize("mutation", ["sku", "amount", "type", "duplicate", "item", "cart", "epoch"])
def test_dispute_rejects_inconsistent_evidence(mutation):
    from tests.protocol.test_protocol_core import _build_full_valid_bundle
    from backend.protocol import verify_dispute_bundle
    pk_m, pk_b, bundle, witness = _build_full_valid_bundle()
    cap = bundle["capture_audits"][-1]
    if mutation == "cart":
        bundle["initial_cart"][0]["qty"] = True
    elif mutation == "epoch":
        bundle["reauth_epochs"][0]["uncaptured_cents"] = 1
    else:
        cap.update({"sku": {"settled_sku": None}, "amount": {"amount_cents": "2800"},
                    "type": {"capture_type": "OTHER"}, "duplicate": {"paypal_capture_id": "CAP-STOCK"},
                    "item": {"item_idx": None}}[mutation])
    assert not verify_dispute_bundle(pk_m, pk_b, bundle, witness).valid
