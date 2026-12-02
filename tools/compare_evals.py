#!/usr/bin/env python3
"""Compare evaluation results written by check_lightroom.py --json (week 4, M9).

    compare_evals.py run_a.json [run_b.json ...]

For each file: passes per scenario, the pass rate and a 95% Wilson interval
(a range that the true pass rate is likely inside, given only n episodes).
With two files it also says whether the difference is larger than the noise:
if the two intervals overlap, the data cannot tell the two agents apart yet.
"""
import json
import math
import sys
from pathlib import Path


def wilson(k, n, z=1.96):
    """95% interval for a pass rate k/n (Wilson score interval)."""
    if n == 0:
        return 0.0, 1.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def table(run):
    rows = {}
    for e in run["episodes"]:
        k, n = rows.get(e["scenario"], (0, 0))
        rows[e["scenario"]] = (k + bool(e["pass"]), n + 1)
    rows["ALL"] = (sum(k for k, _ in rows.values()), sum(n for _, n in rows.values()))
    return rows


def label(run, path):
    who = Path(run.get("agent", "?")).name
    if who == "baseline.py":          # the baseline uses no model, whatever was set in the environment
        return f"{Path(path).name}: {who}, no model"
    model = run.get("model") or "-"
    return f"{Path(path).name}: {who}, model {model}, T={run.get('temperature', '?')}"


def main(paths):
    if not paths:
        print(__doc__)
        return 2
    runs = [json.loads(Path(p).read_text()) for p in paths]
    tables = [table(r) for r in runs]
    for r, t, p in zip(runs, tables, paths):
        print(label(r, p))
        secs = [e["seconds"] for e in r["episodes"]]
        for sc, (k, n) in t.items():
            lo, hi = wilson(k, n)
            print(f"  {sc:<10} {k:>3}/{n:<3}  {k / n:6.0%}   95% interval {lo:4.0%} .. {hi:4.0%}")
        print(f"  time: {sum(secs):.0f} s total, {sum(secs) / max(1, len(secs)):.1f} s per episode")
    if len(runs) == 2:
        print("\ncompare (first vs second):")
        sets = [{(e["scenario"], e["seed"]) for e in r["episodes"]} for r in runs]
        if sets[0] != sets[1]:     # ALL over different sets would compare apples with oranges
            common = sets[0] & sets[1]
            print(f"  WARNING: the two files were graded on different scenarios or seeds; "
                  f"ALL below uses only the {len(common)} episode(s) both have")
            tables = [table({"episodes": [e for e in r["episodes"] if (e["scenario"], e["seed"]) in common]})
                      for r in runs]
        for sc in tables[0]:
            if sc not in tables[1]:
                continue
            (k1, n1), (k2, n2) = tables[0][sc], tables[1][sc]
            a, b = wilson(k1, n1), wilson(k2, n2)
            overlap = a[0] <= b[1] and b[0] <= a[1]
            verdict = "cannot tell apart (intervals overlap)" if overlap else (
                "first is better" if k1 / n1 > k2 / n2 else "second is better")
            print(f"  {sc:<10} {k1}/{n1} vs {k2}/{n2}: {verdict}")
        same = {(e["scenario"], e["seed"]): e["pass"] for e in runs[0]["episodes"]}
        flips = [(e["scenario"], e["seed"]) for e in runs[1]["episodes"]
                 if (e["scenario"], e["seed"]) in same and same[(e["scenario"], e["seed"])] != e["pass"]]
        print(f"  same scenario and seed, different result: {len(flips)} episode(s)"
              + (f" e.g. {flips[:3]}" if flips else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
