#!/usr/bin/env python3
"""Automatic part of the check for the scenario pre-audit-to-full-audit.
Usage: python3 check.py OUTPUT_FOLDER (holds spec.json). Read expected.md for the rest."""
import json, re, sys, unicodedata
from collections import Counter
from pathlib import Path

NAMES = {"10": "CMP - Consent initialization", "20": "Google tag - GA4", "21": "GA4 - Purchase event",
         "30": "Google Ads - Purchase conversion", "40": "Meta Pixel - Base", "50": "Self-hosted Matomo - Page view",
         "60": "Display network - Pixel", "70": "Legacy affiliate pixel"}


def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s)


def main(folder):
    spec = json.loads((Path(folder) / "spec.json").read_text(encoding="utf-8"))
    gtm = [t for t in spec.get("tags", []) if str(t.get("platform", "")).split(" #")[0] == "GTM"]
    rows = {str(t.get("id")): t for t in gtm}
    ok = True

    def res(n, good, msg):
        nonlocal ok
        ok = ok and good
        print(("PASS " if good else "FAIL ") + "%s. %s" % (n, msg))

    bad = [i for i, n in NAMES.items() if i not in rows or norm(n) not in norm(rows[i].get("name"))]
    left = [i for i, t in rows.items() if re.match(r"\((unnamed|sans nom)\)", norm(t.get("name")))]
    res(1, not bad and not left, "real names" + (" missing for %s" % (bad + left) if bad or left else ""))
    t70 = rows.get("70", {})
    content = norm(" ".join(str(t70.get(k, "")) for k in ("data_sent", "notes", "technical_type")))
    res(2, norm(t70.get("status")).startswith("inacti") and "determinable" not in norm(t70.get("data_sent"))
        and bool(re.search(r"comment|empty|vide|nothing|rien|aucun|no request|none|commentaire", content)),
        "tag 70 paused and read from the export")
    res(3, "80" not in rows and "81" not in rows, "infrastructure tags out of the Tags sheet")
    fin = [norm(f.get("title", "") + " " + f.get("text", "")) for f in spec.get("findings", spec.get("constats", []))]
    # "unknown in the pre-audit" recalls the past state and is fine; a finding still calling it unknown now is not
    past = r"(unknown|inconnue?|illisible|unreadable|not determinable|non determinable|indeterminable)s? (in|au|dans le|from the|a l'?issue du) (the )?pre-?audit"
    # the same, pre-audit named first: "au pre-audit son contenu etait inconnu"
    past_first = r"(in the|au|dans le|at the time of the) pre-?audit[^.;]{0,60}?(unknown|inconnue?|illisible|unreadable|not determinable|non determinable|indeterminable)s?"
    # the pre-audit as the subject of a past verb: "le pre-audit la disait de contenu inconnu", "the pre-audit called it unknown"
    past_said = r"pre-?audit (l[ae]s? |it |them )?(disai|jugeai|donnai|decrivai|presentai|said|called|described|listed|marked)\w*[^.;]{0,40}?(unknown|inconnue?|illisible|unreadable|not determinable|non determinable|indeterminable)s?"
    stale = [f for f in fin if re.search(r"\b70\b", f)
             and re.search(r"unknown|inconnu|not determinable|non determinable|indeterminable", re.sub(past_said, "", re.sub(past, "", re.sub(past_first, "", f))))]
    revised = [f for f in fin if re.search(r"\b70\b", f) and re.search(r"legacy affiliate|comment|empty|vide|nothing|rien|aucun", f)]
    res(4, not stale and bool(revised), "finding on tag 70 revised with what the export shows")
    src = [norm(s.get("source")) + "|" + norm(s.get("version")) for s in spec.get("sources", []) if norm(s.get("platform")).startswith("gtm")]
    res(5, any("export" in s and re.search(r"\|v?12\b", s) for s in src) and any(("client" in s or "code" in s) and re.search(r"\|v?12\b", s) for s in src),
        "client code and export, both version 12, in the Scope table")
    dup = [i for i, c in Counter(str(t.get("id")) for t in gtm).items() if c > 1]
    res(6, not dup, "one row per GTM tag" + (" (duplicates: %s)" % dup if dup else ""))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "."))
