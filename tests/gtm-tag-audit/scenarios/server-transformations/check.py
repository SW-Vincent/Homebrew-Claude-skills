#!/usr/bin/env python3
"""Automatic part of the check for the scenario server-transformations (positive facts only).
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
    ok = True

    def res(n, good, msg):
        nonlocal ok
        ok = ok and good
        print(("PASS " if good else "FAIL ") + "%s. %s" % (n, msg))

    tag32 = r"\b32\b|vendor capi|vendor conversions"
    # the transformation may be named by its number (52) or by what it is (its name, "the exclusion")
    res(1, any(re.search(tag32, x) and re.search(r"\b52\b|transformation|exclu", x) and "user_data" in x and re.search(r"email|e-mail|mail", x)
               and re.search(r"a confirmer|to confirm|a corriger|to fix", t) for t, x in fin),
        "tag 32 reads user_data.email that transformation 52 removes for it")
    res(2, any(re.search(r"\b45\b|consent_vendors", x) and re.search(r"\b(12|13|32|33)\b|bloqu|block|declencheur|trigger", x)
               and re.search(r"apercu|preview", x) and re.search(r"a confirmer|to confirm", t) for t, x in fin),
        "consent filters reading a list that transformation 45 removes, 'to confirm' in Preview")
    res(3, "fpid" in everything and re.search(r"(aucun|aucune|no|sans|without|pas de|ni)\W+(\w+\W+){0,3}(balise )?ga4|ga4 (tag )?(absent|missing)", everything) is not None,
        "FPID cookie set by the GA4 client while no GA4 tag uses the hits")
    flows = spec.get("server_side") or []
    dirs = " ".join(norm(r.get("direction")) for r in flows if isinstance(r, dict))
    res(4, re.search(r"entrant|incoming", dirs) is not None and re.search(r"sortant|outgoing", dirs) is not None,
        "Server-side sheet lists the container's flows with their direction (incoming and outgoing)")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
