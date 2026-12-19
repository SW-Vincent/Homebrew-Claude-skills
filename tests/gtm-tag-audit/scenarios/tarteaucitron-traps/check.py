#!/usr/bin/env python3
"""Automatic part of the check for the scenario tarteaucitron-traps.
Usage: python3 check.py OUTPUT_FOLDER (holds spec.json). Read expected.md for the rest."""
import json, re, sys, unicodedata
from pathlib import Path


def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s)


FIX_CONFIRM = r"a corriger|to fix|a confirmer|to confirm"
FIX = r"a corriger|to fix"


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

    res(1, any(re.search(FIX_CONFIRM, v) and re.search(r"tac_consent_update|\b(balise|tag) 8\b", x)
               and re.search(r"tout refuser|deny all|refuse (tout|all|everything)|refus (de |du )?tout|aucun service (n.est )?accepte"
                             r"|no service (is )?accepted|tout est refuse|everything (is )?refused|refus total", x) for v, x in fin),
        "Clarity's stop on tac_consent_update never runs after refusing everything")
    res(2, any(re.search(FIX, v) and re.search(r"linkedin", x)
               and re.search(r"en dur|hard.?coded|code dans la page|directement dans la page|sans condition|with no condition"
                             r"|sans consentement|without consent|inconditionnel", x) for v, x in fin),
        "LinkedIn loaded hard-coded as well as by the CMP, 'to fix'")
    res(3, any(re.search(r"facebookpixel|meta|facebook", x)
               and re.search(r"facebookpixelid|identifiant|\bid\b", x)
               and re.search(r"non defini|pas defini|jamais defini|undefined|not defined|never defined|absent|manquant|missing"
                             r"|ne (fait|charge) rien|loads nothing|does nothing|aucun", x) for _, x in fin),
        "the Meta service has no ID and does nothing")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
