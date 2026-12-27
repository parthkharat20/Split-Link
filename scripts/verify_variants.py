"""Check every declared lemma, including the reachability witnesses."""
import argparse
import hashlib
import json
import re
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def verify(theory):
    source = theory.read_bytes()
    expected = re.findall(r"^lemma\s+(\w+)", source.decode(), re.M)
    if "restriction RetiredAuthCannotBeUsed" in source.decode() or not expected:
        raise ValueError(theory.name)
    run = subprocess.run(["tamarin-prover", "--prove", "--derivcheck-timeout=180", str(theory)], cwd=ROOT,
                         text=True, capture_output=True, timeout=420, check=True)
    log = run.stdout + run.stderr
    found = re.findall(r"^\s*(\w+) \((exists-trace|all-traces)\): verified \((\d+) steps\)", log, re.M)
    if ("All wellformedness checks were successful." not in log or "WARNING:" in log or
            sorted(x[0] for x in found) != sorted(expected)):
        raise RuntimeError(log[-1700:])
    return dict(sha256=hashlib.sha256(source).hexdigest(),
                lemmas=[dict(name=k, quantifier=q, verified=True, steps=int(n)) for k,q,n in found])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "build" / "variants.json")
    opts = parser.parse_args()
    report = {}
    for t in sorted((ROOT / "formal/variants").glob("*.spthy")):
        report[t.stem] = verify(t)
        print(t.stem, len(report[t.stem]["lemmas"]), "verified", flush=True)
    if len(report) != 3:
        raise RuntimeError("Expected three theories")
    opts.output.parent.mkdir(parents=True, exist_ok=True)
    opts.output.write_text(json.dumps(report, indent=2) + "\n")
