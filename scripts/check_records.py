"""Check the saved evidence and redraw the independent-order timing figure."""
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean, stdev

from monitor.check import check


ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results/research"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify():
    variants = json.loads((RESULTS/"variants.json").read_text())
    expected = {"SplitLinkSettlement": 9, "SplitLinkSlots": 9, "TwoRotations": 3}
    require(set(variants) == set(expected), "Unexpected model inventory")
    for name, count in expected.items():
        data = variants[name]
        source = ROOT / f"formal/variants/{name}.spthy"
        require(sha256(source.read_bytes()).hexdigest() == data["sha256"], name)
        require(len(data["lemmas"]) == count and all(r["verified"] is True for r in data["lemmas"]), name)
    trace = json.loads((ROOT / "examples/settlement.json").read_text())
    require(check(trace)["status"] == "complete", "Settlement fixture")
    conformance = json.loads((RESULTS/"conformance.json").read_text())
    require(sum(conformance["rule_counts"].values()) == conformance["total_rule_transitions"]
            and conformance["violations_found"] == 0, "Inconsistent telemetry")
    data = json.loads((RESULTS/"contention.json").read_text())
    races = data["barrier_races"]
    require(len(races) == 8 and len(data["crash_timeout_matrix"]) == 6, "Missing races or faults")
    for case in races:
        require(case["succeeded_200"] == 1 and case["rejected_conflict"] == case["workers"]-1
                and not case["server_5xx"] and not case["conservation_errors"], "Race outcome")
    groups = data["lock_contention_ablation_reps"]
    grid = {(rtt,n) for rtt in (100,200) for n in (2,4,8,16)}
    require(len(groups) == len(grid), "Wrong number of contention cells")
    for row in groups:
        n = row["workers"]
        grid.remove((row["simulated_rtt_ms"], n))
        require(row["reps"] == len(row["runs"]) == 5, "Repetitions")
        for trial in row["runs"]:
            for mode in ("coarse_blocking", "split_phase"):
                measured = trial[mode]
                require(measured["succeeded_200"] == len(measured["samples_ms"]) == n and
                        measured["conservation_errors"] == 0, mode)
        values = [trial["throughput_speedup_x"] for trial in row["runs"]]
        require(values == row["speedup_runs"] and round(mean(values), 2) == row["speedup_mean_x"]
                and round(stdev(values), 2) == row["speedup_stdev_x"], "Speedup summary")
        for mode,label in (("coarse_blocking","coarse"), ("split_phase","split")):
            require(round(mean(t[mode]["wall_ms"] for t in row["runs"]), 2) ==
                    row[label+"_wall_mean_ms"], "Wall time summary")
    return groups


def draw(groups):
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 840 388" role="img">',
           '<title>Independent orders, five paired throughput ratios per configuration</title>',
           '<rect width="840" height="388" fill="white"/>',
           '<g font-family="Arial,sans-serif" font-size="15" fill="#1c3446">',
           '<text x="20" y="28" font-size="17" font-weight="bold">Split-phase throughput relative to holding the write lock</text>',
           '<text x="20" y="58">Delay</text><text x="113" y="58">Orders</text><text x="756" y="58">Mean</text>']
    high = int(max(max(r["speedup_runs"]) for r in groups) // 2 + 1) * 2
    def x(ratio):
        return round(202 + 507 * ratio / high, 2)
    for tick in range(0, high+1, 2):
        svg.append(f'<path d="M{x(tick)} 68v251" stroke="#dae2e8"/>')
        svg.append(f'<text x="{x(tick)}" y="343" text-anchor="middle">{tick}×</text>')
    svg.append(f'<path d="M{x(1)} 68v251" stroke="#708090" stroke-dasharray="3 3"/>')
    for i,r in enumerate(groups):
        y = 84 + i*31 + (12 if i>=4 else 0)
        color = "#1b6e72" if r["simulated_rtt_ms"] == 100 else "#394fa0"
        if i % 4 == 0:
            svg.append(f'<text x="20" y="{y+5}">{r["simulated_rtt_ms"]} ms</text>')
        svg.append(f'<text x="138" y="{y+5}" text-anchor="middle">{r["workers"]}</text>')
        vals = r["speedup_runs"]
        svg.append(f'<path d="M{x(min(vals))} {y}H{x(max(vals))}" stroke="{color}"/>')
        for j,v in enumerate(vals):
            svg.append(f'<circle cx="{x(v)}" cy="{y+3*(j-2)}" r="3.3" fill="{color}" opacity=".75"/>')
        svg.append(f'<text x="756" y="{y+5}">{r["speedup_mean_x"]:.2f}×</text>')
    svg.extend(['<text x="20" y="373" fill="#506472" font-size="14">Each point is one paired run. Lines span the observed range. Dashed line marks equal throughput.</text>', '</g></svg>'])
    return "\n".join(svg) + "\n"


if __name__ == "__main__":
    out = ROOT/"build/contention.svg"
    out.parent.mkdir(exist_ok=True, parents=True)
    out.write_text(draw(verify()))
    print("Verified model hashes, trace, telemetry and contention records")
