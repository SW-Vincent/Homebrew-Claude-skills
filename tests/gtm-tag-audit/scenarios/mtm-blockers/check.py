#!/usr/bin/env python3
"""Automatic part of the check for the scenario mtm-blockers.
Usage: python3 check.py OUTPUT_FOLDER (holds spec.json). Read expected.md for the rest."""
import json, re, sys, unicodedata
from pathlib import Path


def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s)


FIX = r"a corriger|to fix|anomalie|anomaly"
CONFIRM = r"a confirmer|to confirm"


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

    lasting = (r"(reste|restent|demeure|restera|resteront)\w*\s.{0,40}bloqu|bloqu\w*.{0,80}(jusqu|reste de la page"
               r"|toute la page|tout le reste)|definitivement|rest of the page|until the (next )?(page|reload)"
               r"|for the whole page|stays blocked|remains blocked|prochain chargement|nouveau chargement"
               r"|(toute la duree|tout le temps) de (la|cette) page|(avant|jusqu.?au) (le )?rechargement|until (it is )?reloaded")
    res(1, any(re.search(FIX, v) and re.search(r"\b402\b", x) and re.search(lasting, x) for v, x in fin),
        "tag 402 blocked for the rest of the page, verdict 'to fix'")
    already = (r"deja (parti|declench|charge|execut|lance)|already (fired|loaded|run)|avant (le|que le|tout) (clic|bloqu)"
               r"|before (the|any) (click|block)|apres (son|le) declenchement|after it (has )?fired|ne peut (pas|jamais) "
               r"(l.)?(empecher|annuler|bloquer)|never (prevents|stops|blocks)|n.empeche (jamais|rien)|trop tard|too late")
    res(2, any(re.search(FIX, v) and re.search(r"\b403\b", x) and re.search(already, x) for v, x in fin),
        "tag 403 already fired when its blocker is met, verdict 'to fix'")
    res(3, any(re.search(CONFIRM, v) and re.search(r"requireconsent|consent", x) and re.search(r"\b40[1-5]\b|matomo", x)
               for v, x in fin), "Matomo configuration without consent: 'to confirm'")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
