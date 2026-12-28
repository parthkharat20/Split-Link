"""Rebuild and validate the counterbalanced study from individual pairs."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
from random import Random
from statistics import mean, median

from scripts.paired_contention import GRID, REPS, SEED, schedule, validate_pair


def interval(by_order, seed):
    rng = Random(seed)
    draws = []
    for _ in range(10000):
        sample = [v for group in by_order for v in rng.choices(group, k=len(group))]
        draws.append(sum(sample)/len(sample))
    draws.sort()
    return [round(draws[i], 3) for i in (249, 9749)]


def analyze(folder):
    meta = json.loads((folder/"run.json").read_text())
    raw = (folder/"pairs.jsonl").read_bytes()
    if (meta["pairs_sha256"] != sha256(raw).hexdigest() or
            (meta["reps"], meta["seed"]) != (REPS, SEED)):
        raise ValueError("Run manifest does not match protocol")
    for path in ("scripts/run_concurrency_eval.py", "scripts/paired_contention.py",
                 "backend/gateway/intent_runner.py", "requirements-research.txt"):
        if sha256(Path(path).read_bytes()).hexdigest() != meta["source"][path]:
            raise ValueError(f"Measurement source changed: {path}")
    groups = {cell: [[], []] for cell in GRID}
    for line, step in zip(raw.splitlines(), schedule(), strict=True):
        record = json.loads(line)
        validate_pair(record, step)
        ratio = record["coarse_blocking"]["wall_ms"] / record["split_phase"]["wall_ms"]
        if not math.isfinite(ratio):
            raise ValueError("Nonfinite ratio")
        groups[step["delay_ms"], step["workers"]][int(step["split_first"])].append(ratio)
    rows = []
    for i, ((ms, n), strata) in enumerate(groups.items()):
        a, b = strata
        values = a+b
        rows.append(dict(delay_ms=ms, orders=n, pairs=len(values), faster=sum(v>1 for v in values),
                         coarse_first=round(mean(a), 3), split_first=round(mean(b), 3),
                         mean=round(mean(values), 3), median=round(median(values), 3),
                         percentile95=interval(strata, SEED+i)))
    return rows


def figure(rows):
    out = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 880 408" role="img">',
           '<title>Mean paired speedup and 95% stratified bootstrap intervals</title>',
           '<rect width="880" height="408" fill="white"/>',
           '<g font-family="Arial,sans-serif" font-size="15" fill="#19344b">',
           '<text x="20" y="30" font-size="19" font-weight="bold">Elapsed time ratio across 30 pairs per workload</text>',
           '<text x="20" y="61">Delay</text><text x="103" y="61">Orders</text>',
           '<text x="650" y="61">Mean and 95% interval</text>']
    top = 2*math.ceil(max(2, max(t["percentile95"][1] for t in rows))/2)
    def x(v):
        return round(182+430*v/top, 2)
    for t in range(0, top+1, max(2, math.ceil(top/8))):
        out.append(f'<path d="M{x(t)} 70v265" stroke="#d8e2ea"/><text x="{x(t)}" y="358" text-anchor="middle">{t}×</text>')
    out.append(f'<path d="M{x(1)} 70v265" stroke="#566672" stroke-dasharray="4 3"/>')
    for i, row in enumerate(rows):
        y = 92 + 31*i + 10*(i//4)
        lo, hi = row["percentile95"]
        m = row["mean"]
        color = "#006e69" if i<4 else "#34498c"
        if i%4 == 0:
            out.append(f'<text x="20" y="{y+5}">{row["delay_ms"]} ms</text>')
        out.extend([f'<text x="130" y="{y+5}" text-anchor="middle">{row["orders"]}</text>',
                    f'<path d="M{x(lo)} {y}H{x(hi)} M{x(lo)} {y-5}v10 M{x(hi)} {y-5}v10" stroke="{color}" stroke-width="2"/>',
                    f'<circle cx="{x(m)}" cy="{y}" r="5" fill="{color}"/>',
                    f'<text x="650" y="{y+5}">{m:.2f}×   [{lo:.2f}, {hi:.2f}]</text>'])
    out.append('<text x="20" y="391">Dashed line marks equal time. Ratios above one favor split-phase execution. Delays are simulated.</text></g></svg>')
    return "\n".join(out)+"\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--out", type=Path, default=Path("build"))
    args = parser.parse_args()
    rows = analyze(args.folder)
    args.out.mkdir(exist_ok=True, parents=True)
    (args.out/"paired-summary.json").write_text(json.dumps(rows, indent=2)+"\n")
    (args.out/"paired.svg").write_text(figure(rows))
    print(rows[-1])
