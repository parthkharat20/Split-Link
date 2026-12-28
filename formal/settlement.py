"""One transition relation for concrete trace replay and symbolic induction.

An order has slots indexed by item. The tracked slot is arbitrary. A rotation
moves authority to the next epoch and preserves the occupancy of every slot.
"""
from typing import NamedTuple


class Slot(NamedTuple):
    epoch: int
    spent: bool
    payments: int


def transition(slot, rotate, targets_item, requested_epoch, *, choose, both, either, negate):
    """payments is a ghost count. The admission predicate cannot consult it."""
    capture = both(negate(rotate), targets_item)
    enabled = either(rotate, negate(targets_item), both(negate(slot.spent), requested_epoch == slot.epoch))
    return enabled, Slot(choose(rotate, slot.epoch+1, slot.epoch), either(slot.spent, capture),
                         choose(capture, slot.payments+1, slot.payments))


def advance(slot, rotate, targets_item, requested_epoch):
    valid, after = transition(slot, rotate, targets_item, requested_epoch,
                              choose=lambda condition, yes, no: yes if condition else no,
                              both=lambda *xs: all(xs), either=lambda *xs: any(xs), negate=lambda v: not v)
    if not valid:
        raise ValueError("Stale epoch or repeated payment")
    return after


def prove():
    import z3
    epoch, payments, request = z3.Ints("epoch payments request")
    spent, rotate, targeted = z3.Bools("spent rotate targeted")
    before = Slot(epoch, spent, payments)
    enabled, after = transition(before, rotate, targeted, request,
                                choose=z3.If, both=z3.And, either=z3.Or, negate=z3.Not)

    def invariant(s):
        return z3.And(s.epoch >= 0, s.payments == z3.If(s.spent, 1, 0))

    pre = z3.And(invariant(before), enabled)
    capture = z3.And(z3.Not(rotate), targeted)
    checks = {
        "initial": z3.Not(invariant(Slot(0, False, 0))),
        "inductive_step": z3.And(pre, z3.Not(invariant(after))),
        "current_only": z3.And(pre, capture, request != epoch),
        "at_most_once": z3.And(pre, after.payments > 1),
        "rotation_keeps_spent": z3.And(pre, rotate, z3.Or(after.spent != spent, after.epoch != epoch+1)),
        "unrelated_item_unchanged": z3.And(pre, z3.Not(rotate), z3.Not(targeted),
                                            z3.Or(after.spent != spent, after.payments != payments)),
    }
    witnesses = {
        "enabled_rotation_after_payment": z3.And(pre, rotate, spent, epoch > 2),
        "enabled_capture_after_rotation": z3.And(pre, capture, epoch > 2),
    }
    result = {}
    for name, formula in {**checks, **witnesses}.items():
        solver = z3.Solver()
        solver.set(timeout=10000)
        solver.add(formula)
        verdict = solver.check()
        if verdict != (z3.sat if name in witnesses else z3.unsat):
            raise ValueError(f"{name} returned {verdict}")
        result[name] = str(verdict)
    return result
