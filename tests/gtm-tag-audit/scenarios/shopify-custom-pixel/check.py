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
    fin = [(norm(f.get("title")), norm(f.get("title", "") + " " + f.get("text", ""))) for f in spec.get("findings", [])]
    consent = norm(json.dumps(spec.get("consent", spec.get("consentement", [])), ensure_ascii=False))
    sources = norm(json.dumps(spec.get("sources", []), ensure_ascii=False))
    ok = True

    def res(n, good, msg):
        nonlocal ok
        ok = ok and good
        print(("PASS " if good else "FAIL ") + "%s. %s" % (n, msg))

    fix = r"a corriger|to fix"
    res(1, any("pixel" in x and re.search(r"privacypurposes|finalite|purpose|non requis|not required|avant (tout|le) choix|before (any|the) choice|quel que soit", x)
               for _, x in fin), "custom pixel with no consent purpose, loaded whatever the visitor chooses")
    res(2, any("marketingallowed" in x and "granted" in x and re.search(r"boole|true|false", x) and re.search(fix, t)
               for t, x in fin), "marketingAllowed compared to 'granted' while the pixel pushes a boolean, 'to fix'")
    res(3, any(re.search(r"g-xxxxxxxxxx|aw-000000000|000000000", x) and re.search(r"google (&|et|and)? ?youtube|app", x)
               and re.search(fix, t) for t, x in fin), "same Google ID from the Google & YouTube app and the container, 'to fix'")
    res(4, "pixel" in sources, "the custom pixel's code is a row of the Scope table")
    res(5, any("pixel" in x and "consent mode" in x and re.search(r"default|defaut|refus|denied", x) for _, x in fin)
        or ("pixel" in consent and "consent mode" in consent and re.search(r"default|defaut|denied|refus", consent) is not None),
        "Consent Mode set by the pixel (denied by default, updated from the Customer Privacy API)")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
