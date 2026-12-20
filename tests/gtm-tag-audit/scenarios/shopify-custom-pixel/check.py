#!/usr/bin/env python3
"""Automatic part of the check for the scenario shopify-custom-pixel (positive facts only).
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
    consent = norm(json.dumps(spec.get("consent", spec.get("consentement", [])), ensure_ascii=False))
    sources = norm(json.dumps(spec.get("sources", []), ensure_ascii=False))
    ok = True

    def res(n, good, msg):
        nonlocal ok
        ok = ok and good
        print(("PASS " if good else "FAIL ") + "%s. %s" % (n, msg))

    fix = r"a corriger|to fix"
    # the Google & YouTube sales channel app, also called by what it is (Shopify's Google app)
    google_app = r"google (&|et|and)? ?youtube|(application|app|canal( de vente)?) google|google (app|sales channel)"
    res(1, any("pixel" in x and re.search(r"privacypurposes|finalite|purpose|non requis|not required|avant (tout|le) choix|before (any|the) choice|quel que soit", x)
               for _, x in fin), "custom pixel with no consent purpose, loaded whatever the visitor chooses")
    res(2, any("marketingallowed" in x and "granted" in x and re.search(r"boole|true|false", x) and re.search(fix, t)
               for t, x in fin), "marketingAllowed compared to 'granted' while the pixel pushes a boolean, 'to fix'")
    res(3, any(re.search(r"g-xxxxxxxxxx|aw-000000000|000000000", x) and re.search(google_app + r"|app", x)
               and re.search(fix, t) for t, x in fin), "same Google ID from the Google & YouTube app and the container, 'to fix'")
    res(4, "pixel" in sources, "the custom pixel's code is a row of the Scope table")
    res(5, any("pixel" in x and "consent mode" in x and re.search(r"default|defaut|refus|denied", x) for _, x in fin)
        or ("pixel" in consent and "consent mode" in consent and re.search(r"default|defaut|denied|refus", consent) is not None),
        "Consent Mode set by the pixel (denied by default, updated from the Customer Privacy API)")
    # family 3 + family 1: a second Meta pixel hard-coded in the theme, another ID, loaded without consent
    res(6, any("111111111111111" in x and re.search(fix, t)
               and re.search(r"consent|avant (tout|le|son) choix|before (any|the) choice|sans condition|without (any )?condition", x)
               for t, x in fin), "second Meta pixel hard-coded in the theme, 'to fix' for its consent")
    # family 3: tags from several sources, one source recommended (any verdict: families combine)
    res(7, any(re.search(r"(plusieurs|several|multiple|many|various|differentes|autant de|deux|trois|quatre|cinq|six|sept|huit|two|three|four|five|six|seven|eight|\d+) (sources|origines|origins)"
                         r"|sources multiples|eclat|scattered|dispers", x)
               and re.search(r"gestionnaire de balises|tag manager|(dans|vers|in|into) (le conteneur |the container )?gtm|une seule source|single source|source unique|centralis|regroup|consolid"
                                r"|une (seule )?source par (outil|fournisseur|editeur)|one source (per|for each) (tool|vendor)"
                                r"|de preference une seule", x)
               for _, x in fin), "tags loaded from several sources, one source recommended")
    # a choice that is the client's: Google & YouTube app against GTM in the pixel, its own "to decide" finding
    res(8, any(re.search(r"a arbitrer|to decide", t) and re.search(google_app, x) and "gtm" in x
               for t, x in fin), "Google & YouTube app against GTM in the pixel, its own 'to decide' finding")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
