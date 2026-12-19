#!/usr/bin/env python3
"""Automatic part of the check for the scenario user-data-chain (positive facts only).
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

    res(1, any(re.search(r"\b12\b|contact_email", x) and re.search(r"propriete utilisateur|user propert", x)
               and re.search(r"en clair|in clear|non hach|unhashed|not hashed", x) and re.search(r"a corriger|to fix", t)
               for t, x in fin),
        "contact e-mail sent in clear as a GA4 user property, 'to fix'")
    res(2, any(re.search(r"\b11\b|generate_lead|devis|quote", x) and re.search(r"\b52\b|transformation", x)
               and re.search(r"\b32\b|vendor", x) and re.search(r"page|datalayer", x) for _, x in fin),
        "quote e-mail followed from the page to transformation 52 and tag 32")
    # worded many ways: "de serveur a fournisseur", "jamais visible depuis le navigateur", "server to server",
    # or the steps said read and none observed ("chaque etape est lue, aucune n'est observee")
    res(3, re.search(r"serveur a (serveur|fournisseur|regie)|server.to.(server|vendor)"
                     r"|(jamais|non|pas|n.est pas|ne sont pas) visibles? (depuis|dans|par) le navigateur"
                     r"|invisibles? (depuis|dans|par) le navigateur|(not|never) visible (from|in) the browser"
                     r"|(lue?s?|read)[^.;]{0,30}(aucune n.est observee|(non|jamais) observee?s?|not observed|never observed)"
                     r"|aucune (etape )?n.est observee|(none|no step) (is|was) observed", everything) is not None,
        "the server and vendor steps said read, not observed (or server to server)")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
