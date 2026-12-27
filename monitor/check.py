"""Offline settlement monitor. Input is a single order's committed event sequence."""
import argparse
import json
from pathlib import Path


def check(events):
    active, order, epoch = None, None, 0
    seen, settled, latest, approvals = set(), set(), {}, {}
    remaining = 0
    voided = committed = False
    index = 0
    try:
        for index, e in enumerate(events, 1):
            if type(e["seq"]) is not int or e["seq"] != index:
                return {"status": "incomplete", "index": index, "reason": "sequence gap"}
            kind, auth = e["kind"], e["auth"]
            if (type(e["epoch"]) is not int or e["epoch"] < 0 or
                    not isinstance(auth, str) or not auth or type(e["order"]) is not int or e["order"] <= 0):
                raise ValueError("invalid epoch, order or handle")
            if index == 1:
                if kind != "authorized":
                    return {"status": "incomplete", "index": index, "reason": "missing authorization"}
                active, order, remaining = auth, e["order"], e["total"]
                seen.add(active)
                if type(remaining) is not int or remaining <= 0 or not active or e["epoch"] != 0:
                    raise ValueError("invalid authorization")
                continue
            if order != e["order"]:
                raise ValueError("mixed orders")
            if kind == "checkpoint":
                if type(e["held"]) is not int or auth != active or e["epoch"] != epoch or e["held"] != remaining:
                    raise ValueError("checkpoint disagrees with ledger")
                continue
            if voided or remaining == 0:
                raise ValueError("operation after terminal settlement")
            if kind == "rotated":
                if e["previous"] != active or not auth or auth in seen or e["epoch"] != epoch + 1:
                    raise ValueError("invalid rotation")
                active, epoch = auth, epoch + 1
                seen.add(auth)
                continue
            if auth != active or e["epoch"] != epoch:
                raise ValueError("stale authorization")
            if kind in ("notice", "consent"):
                if (type(e["item"]) is not int or e["item"] < 0 or e["item"] in settled or
                        not isinstance(e["notice"], str) or not e["notice"]):
                    raise ValueError("invalid notice or item")
            if kind == "committed":
                if committed:
                    raise ValueError("duplicate commitment")
                committed = True
            elif kind == "notice":
                if type(e["requires_consent"]) is not bool:
                    raise ValueError("invalid consent requirement")
                approvals.pop(e["item"], None)
                latest[e["item"]] = (e["notice"], e["requires_consent"])
            elif kind == "consent":
                if latest.get(e["item"], (None,))[0] != e["notice"]:
                    raise ValueError("superseded or missing notice")
                if e["choice"] not in ("WAIT", "SWAP", "CANCEL"):
                    raise ValueError("invalid choice")
                approvals[e["item"]] = (e["notice"], active, e["choice"])
            elif kind == "capture":
                if not committed:
                    raise ValueError("missing checkout commitment")
                if type(e["amount"]) is not int or not 0 < e["amount"] <= remaining:
                    raise ValueError("capture outside outstanding balance")
                if not isinstance(e["items"], list) or not e["items"]:
                    raise ValueError("missing captured items")
                for item in e["items"]:
                    if type(item) is not int or item < 0 or item in settled:
                        raise ValueError("duplicate or invalid item")
                    notice, needed = latest.get(item, (None, False))
                    approval = approvals.get(item)
                    if approval is not None and approval[2] == "CANCEL":
                        raise ValueError("capture after cancellation")
                    if needed and (not approval or approval[:2] != (notice, active)):
                        raise ValueError("missing consent for current notice and handle")
                    if e.get("release") and approval != (notice, active, "SWAP"):
                        raise ValueError("missing consent for current notice and handle")
                    settled.add(item)
                remaining -= e["amount"]
                if type(e.get("release", 0)) is not int or e.get("release", 0) not in (0, remaining):
                    raise ValueError("invalid residual release")
                remaining -= e.get("release", 0)
            elif kind == "void":
                remaining, voided = 0, True
            else:
                raise ValueError("unrecognized event")
    except (KeyError, ValueError, TypeError) as exc:
        return {"status": "violation", "index": index, "reason": str(exc)}
    return {"status": "complete" if index and not remaining else "incomplete",
            "events": index, "remaining": remaining}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("events", type=Path)
    result = check(json.loads(parser.parse_args().events.read_text()))
    print(json.dumps(result, indent=2))
    raise SystemExit({"complete": 0, "violation": 1, "incomplete": 2}[result["status"]])
