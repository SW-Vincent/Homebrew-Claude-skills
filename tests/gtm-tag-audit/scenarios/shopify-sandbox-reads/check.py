#!/usr/bin/env python3
"""Automatic part of the check for the scenario shopify-sandbox-reads (positive facts only).
Usage: python3 check.py OUTPUT_FOLDER (holds spec.json). Read expected.md for the rest."""
import json, re, sys, unicodedata
from pathlib import Path


def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s)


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
    everything = norm(json.dumps(spec, ensure_ascii=False))
    sources = norm(json.dumps(spec.get("sources", []), ensure_ascii=False))
    ok = True

    def res(n, good, msg):
        nonlocal ok
        ok = ok and good
        print(("PASS " if good else "FAIL ") + "%s. %s" % (n, msg))

    fix = r"a corriger|to fix"
    res(1, any("clientid" in x and "client_id" in x and re.search(fix, t) for t, x in fin),
        "clientId read while the pixel pushes client_id, 'to fix'")
    res(2, any(re.search(r"vendor|item_brand|marque|brand", x) and re.search(r"globa|variable (javascript|js)|javascript variable|js variable", x)
               and re.search(fix, t) for t, x in fin),
        "JavaScript variable on the global data...vendor, never created in the sandbox, 'to fix'")
    res(3, any("ad_user_data" in x and "saleofdata" in x for _, x in fin),
        "ad_user_data set from saleOfDataAllowed rather than marketingAllowed")
    res(4, "klaviyo" in everything and "swym" in everything, "Klaviyo and Swym app pixels named")
    res(5, any(re.search(r"asyncload|script ?tag|reviews-example|feed-example|mail-example", x) for _, x in fin),
        "app scripts loaded by the theme's asyncLoad listed")
    res(6, "pixel" in sources, "the custom pixel's code is a row of the Scope table")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
