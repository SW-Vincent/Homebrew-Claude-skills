#!/usr/bin/env python3
"""Automatic part of the check for the scenario server-template-api-versions (positive facts only).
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
    ok = True

    def res(n, good, msg):
        nonlocal ok
        ok = ok and good
        print(("PASS " if good else "FAIL ") + "%s. %s" % (n, msg))

    res(1, any("202409" in x and re.search(r"linkedin|\b30\b", x) and re.search(r"apercu|preview", x)
               and re.search(r"mettre a jour|mise a jour|update|modele|template", x)
               and re.search(r"a corriger|to fix|a confirmer|to confirm", t) for t, x in fin),
        "LinkedIn 202409 used by tag 30: probably refused, update the template and read the preview")
    # the leftover may sit in the same finding as 202409: look for its own wording near 202301
    def leftover(t, x):
        if "202301" not in x:
            return False
        if "202409" not in x:
            return re.search(r"a surveiller|to watch|a exclure|to exclude", t) is not None
        near = x[max(0, x.find("202301") - 300): x.find("202301") + 300]
        return re.search(r"a surveiller|to watch|a exclure|to exclude|residu|leftover|pause|aucune balise active|no active tag", near) is not None
    res(2, any(leftover(t, x) for t, x in fin), "202301 in the paused template: a leftover (to watch / to exclude)")
    res(3, any("v21.0" in x or "v21" in x for t, x in fin), "Meta v21.0 named in a finding")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
