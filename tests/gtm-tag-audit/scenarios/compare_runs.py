#!/usr/bin/env python3
"""Compare two versions of the skill on the scenarios, over several runs.

Layout of RUNS_DIR (one folder per run, each holding the out/ folder the model under test wrote):
    RUNS_DIR/<scenario>/<version>/run-<n>/out/spec.json
e.g. RUNS_DIR/server-side-update-list-only/old/run-1/out/spec.json

Usage: python3 compare_runs.py RUNS_DIR [--versions old,new]

Runs each scenario's check.py on every run, then prints one line per run and, per criterion, how many
runs pass in each version. A criterion that only prints on failure counts as passed when it is absent.
Read the result for three things: a criterion passed by both versions every time does not tell them
apart (a safeguard, not a measure of progress); a criterion that passes in one run and fails in the
other is unstable (the skill, or the check itself, to look at); a failure is matched on text, so read
the finding before concluding.
"""
import argparse, re, subprocess, sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
LINE = re.compile(r"^(PASS|FAIL) (\w+)\.")


def check(scenario, out):
    p = subprocess.run([sys.executable, str(HERE / scenario / "check.py"), str(out)], capture_output=True, text=True)
    res = defaultdict(lambda: True)
    for line in p.stdout.splitlines():
        m = LINE.match(line)
        if m:
            res[m.group(2)] = res[m.group(2)] and m.group(1) == "PASS"
    return dict(res), p.returncode


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs_dir")
    ap.add_argument("--versions", default="old,new")
    a = ap.parse_args()
    versions = a.versions.split(",")
    root = Path(a.runs_dir)
    for scenario in sorted(d.name for d in root.iterdir() if (HERE / d.name / "check.py").exists()):
        results = {}
        for v in versions:
            for run in sorted((root / scenario / v).glob("run-*")):
                if (run / "out" / "spec.json").exists():
                    results[(v, run.name)] = check(scenario, run / "out")
        crits = sorted({c for r, _ in results.values() for c in r}, key=lambda c: (len(c), c))
        print(f"\n== {scenario}")
        for (v, run), (r, rc) in results.items():
            marks = " ".join(("ok " if r.get(c, True) else "KO ") + c for c in crits)
            print(f"  {v:>6} {run}: {'PASS' if rc == 0 else 'FAIL'}   {marks}")
        for c in crits:
            cells = []
            for v in versions:
                runs = [r.get(c, True) for (vv, _), (r, _) in results.items() if vv == v]
                cells.append(f"{v} {sum(runs)}/{len(runs)}")
            flat = [r.get(c, True) for r, _ in results.values()]
            note = "  (passed everywhere: does not tell versions apart)" if all(flat) else ""
            print(f"  criterion {c:>3}: " + "   ".join(cells) + note)


if __name__ == "__main__":
    main()
