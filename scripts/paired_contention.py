"""Run the randomized contention study, with a recoverable log of complete pairs."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
from random import Random
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone

GRID = [(ms, orders) for ms in (100, 200) for orders in (2, 4, 8, 16)]
SEED = 20261228
REPS = 30


def schedule(reps=REPS, seed=SEED):
    """Balance the two orders within each cell. Shuffle the cell visit order each round."""
    if reps < 2 or reps % 2:
        raise ValueError("Need a positive even number of rounds")
    rng = Random(seed)
    choices = {}
    for cell in GRID:
        choices[cell] = [False, True] * (reps // 2)
        rng.shuffle(choices[cell])
    for index in range(reps):
        for ms, workers in rng.sample(GRID, len(GRID)):
            yield dict(round=index+1, delay_ms=ms, workers=workers, split_first=choices[ms, workers][index])


def validate_pair(record, plan):
    if record["plan"] != plan:
        raise ValueError("Pair outside the registered schedule")
    for name in ("split_phase", "coarse_blocking"):
        values = record[name]
        if (values["succeeded_200"] != plan["workers"] or values["conservation_errors"]
                or len(values["samples_ms"]) != plan["workers"] or values["wall_ms"] <= 0
                or any(v <= 0 for v in values["samples_ms"])):
            raise ValueError(f"Incomplete or inconsistent pair {plan}")


def measure(directory, reps, seed):
    os.environ.update(SPLITLINK_PROFILE="demo", PAYPAL_MODE="mock", USE_MOCK_PAYPAL="true",
                      ACTIVE_LLM_PROVIDER="mock", GEMINI_API_KEY="", GROQ_API_KEY="",
                      ANTHROPIC_API_KEY="", AUTO_SEED_DEMO_DATA="false")
    from scripts.run_concurrency_eval import run_lock_contention_ablation
    directory.mkdir(exist_ok=False, parents=True)
    plan = list(schedule(reps, seed))
    meta = dict(start=datetime.now(timezone.utc).isoformat(), seed=seed, reps=reps,
                python=platform.python_version(), system=platform.system(), machine=platform.machine(),
                cpu_count=os.cpu_count(), sqlite=sqlite3.sqlite_version, timer="perf_counter",
                revision=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
                if Path(".git").exists() else os.environ.get("SOURCE_REVISION", "unversioned"),
                source={p: sha256(Path(p).read_bytes()).hexdigest() for p in
                        ("scripts/run_concurrency_eval.py", "scripts/paired_contention.py",
                         "backend/gateway/intent_runner.py", "requirements-research.txt")})
    with (directory/"pairs.jsonl").open("x") as dest:
        for n, step in enumerate(plan, 1):
            row, = run_lock_contention_ablation((step["workers"],), (step["delay_ms"],),
                                                split_first=step["split_first"])
            record = dict(plan=step, coarse_blocking=row["coarse_blocking"], split_phase=row["split_phase"])
            validate_pair(record, step)
            print(json.dumps(record, separators=(",", ":")), file=dest, flush=True)
            print(n, len(plan), step, flush=True)
    meta["end"] = datetime.now(timezone.utc).isoformat()
    meta["pairs_sha256"] = sha256((directory/"pairs.jsonl").read_bytes()).hexdigest()
    (directory/"run.json").write_text(json.dumps(meta, indent=2)+"\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--reps", type=int, default=REPS)
    p.add_argument("--seed", type=int, default=SEED)
    args = p.parse_args()
    measure(args.out, args.reps, args.seed)
