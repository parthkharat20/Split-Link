import json
from pathlib import Path
import pytest
from formal.settlement import Slot, advance, prove
from monitor.correspondence import project
from scripts.paired_contention import GRID, schedule, validate_pair


def test_design():
    plan = list(schedule())
    assert len(plan) == 240
    for cell in GRID:
        subset = [x for x in plan if (x["delay_ms"], x["workers"]) == cell]
        assert [s["round"] for s in subset] == list(range(1, 31))
        assert sum(s["split_first"] for s in subset) == 15
    assert plan != list(schedule(seed=718))
    with pytest.raises(ValueError):
        list(schedule(3))


def test_incomplete_pair():
    step = next(schedule())
    arm = dict(samples_ms=[1]*step["workers"], succeeded_200=step["workers"], wall_ms=1, conservation_errors=0)
    pair = dict(plan=step, coarse_blocking=arm, split_phase=arm)
    validate_pair(pair, step)
    with pytest.raises(ValueError):
        validate_pair(dict(pair, split_phase=dict(arm, succeeded_200=0)), step)


def test_no_double_settlement_across_rotations():
    slot = advance(Slot(0, False, 0), False, True, 0)
    for i in range(1, 101):
        slot = advance(slot, True, False, i)
    assert slot == Slot(100, True, 1)
    with pytest.raises(ValueError):
        advance(slot, False, True, 100)
    with pytest.raises(ValueError):
        advance(Slot(100, False, 0), False, True, 99)


def test_saved_correspondence():
    result = json.loads(Path("results/research/correspondence.json").read_text())
    assert prove() == result["obligations"]
    assert [x["depth"] for x in result["traces"]] == [1, 2, 3, 4, 8, 16]
    for row in result["traces"]:
        assert project(row["events"], [0, 1, 2]) == row["projection"]
        with pytest.raises(ValueError):
            project(row["events"], [0, 1])
