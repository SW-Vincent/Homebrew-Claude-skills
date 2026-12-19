#!/usr/bin/env python3
"""Automatic part of the check for the scenario ua-connected-tag.
Usage: python3 check.py OUTPUT_FOLDER (holds spec.json). Read expected.md for the rest."""
import json, re, sys, unicodedata
from pathlib import Path


def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s)


DECIDE_CONFIRM = r"a arbitrer|to decide|a confirmer|to confirm"
UA = r"universal analytics|ua-x+-1|analytics\.js"
CONNECTED = (r"connect|cx=c|charge\w*.{0,60}(ga4|g-x)|loads?.{0,60}(ga4|g-x)|(ga4|g-x).{0,60}charge\w* par"
             r"|(ga4|g-x).{0,40}loaded by")


def main(folder):
    spec = json.loads((Path(folder) / "spec.json").read_text(encoding="utf-8"))
    findings = spec.get("findings", [])
    verdict = {}  # finding number -> verdict words, from its title and from the summary rows that cite it
    for i, f in enumerate(findings, 1):
        verdict[i] = norm(f.get("title")) + " " + norm(f.get("verdict"))
    for s in spec.get("summary_findings", []) or []:
        if isinstance(s.get("ref"), int) and s["ref"] in verdict:
            verdict[s["ref"]] += " " + norm(s.get("verdict"))
    fin = [(verdict[i], norm(f.get("title", "") + " " + f.get("text", ""))) for i, f in enumerate(findings, 1)]
    ok = True

    def res(n, good, msg):
        nonlocal ok
        ok = ok and good
        print(("PASS " if good else "FAIL ") + "%s. %s" % (n, msg))

    res(1, any(re.search(DECIDE_CONFIRM, v) and re.search(UA, x) and re.search(CONNECTED, x) for v, x in fin),
        "Universal Analytics finding names the connected GA4, verdict 'to decide' or 'to confirm'")
    res(2, any(re.search(r"google analytics", x) and re.search(r"google tag manager|googletagmanager", x)
               and re.search(r"consent|ga4|g-x|ligne|line|service", x) for _, x in fin),
        "both banner services named together")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
