"""Project a monitored, completed order onto item settlement transitions."""
from formal.settlement import Slot, advance
from monitor.check import check


def project(events, item_ids):
    verdict = check(events)
    if verdict["status"] != "complete":
        raise ValueError(f"Cannot project {verdict}")
    if not item_ids or len(set(item_ids)) != len(item_ids) or any(type(i) != int or i < 0 for i in item_ids):
        raise ValueError("Expected distinct cart indexes")
    slots = {i: Slot(0, False, 0) for i in item_ids}
    active = events[0]["auth"]
    steps = []
    for event in events[1:]:
        kind = event["kind"]
        if kind not in ("rotated", "capture"):
            continue
        rotation = kind == "rotated"
        targets = [] if rotation else event["items"]
        if not set(targets) <= slots.keys():
            raise ValueError("Captured item outside cart")
        if (event["previous"] if rotation else event["auth"]) != active:
            raise ValueError("Wrong authorization")
        slots = {i: advance(s, rotation, i in targets, event["epoch"]) for i, s in slots.items()}
        if any(s.epoch != event["epoch"] for s in slots.values()):
            raise ValueError("Epoch mismatch")
        active = event["auth"]
        steps.append(dict(seq=event["seq"], action=kind, epoch=event["epoch"],
                          paid=sorted(i for i, slot in slots.items() if slot.spent)))
    return steps
