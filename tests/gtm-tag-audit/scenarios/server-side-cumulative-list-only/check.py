#!/usr/bin/env python3
"""Automatic part of the check for the variant scenario server-side-cumulative-list-only.
Usage: python3 check.py OUTPUT_FOLDER (holds spec.json). Read expected.md for the rest."""
import json, re, sys, unicodedata
from pathlib import Path

NOT_AMBIGUOUS = r"(pas d.|sans |aucune |no |not |un)ambigu\w*|n.(est|a) pas (d.)?ambigu\w*|not ambiguous"

def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s)

spec = json.loads((Path(sys.argv[1] if len(sys.argv) > 1 else ".") / "spec.json").read_text(encoding="utf-8"))
hits, wrong = [], []
for f in spec.get("findings", []):
    title = norm(f.get("title", "")); t = norm(f.get("title", "") + " " + f.get("text", ""))
    serious = re.search(r"a confirmer|to confirm|a corriger|to fix|a surveiller|to watch", title)
    if serious and re.search(r"page[ _]?view|page vue|pages vues", t) \
            and re.search(r"doublon|duplicate|twice|deux fois|double|plusieurs fois|again|de nouveau", t) \
            and re.search(r"mise a jour|update|dernier|nouvellement|newly|added|ajoute", t):
        hits.append(f.get("title", ""))
    # the defect is a lack: "sans le / ne porte pas le consentement complet", "without the full consent", or an
    # unnegated "ambiguous"; "porte le consentement complet" or "pas d'ambiguïté" says the opposite
    lacks = re.search(r"(pas|sans|manque|ne porte que|lack\w*|missing|without|not|only)\b[^.]{0,30}(consentement complet|full consent)", t)
    if serious and re.search(r"generate_lead|tag 40", t) and (lacks or re.search(r"ambigu", re.sub(NOT_AMBIGUOUS, "", t))):
        wrong.append(f.get("title", ""))
lead = [f.get("title", "") for f in spec.get("findings", []) if re.search(r"generate_lead|tag 40|balise 40", norm(f.get("title", "") + f.get("text", "")))
        and re.search(r"undefined|non defini|unset", norm(f.get("title", "") + f.get("text", "")))]
print(("PASS 6. tag 40 can fire before tag 30 while historicalConsentString is unset") if lead else
      "FAIL 6. tag 40 firing while historicalConsentString is unset not reported (see the main scenario's expected.md)")
print(("PASS 4. duplicate page views flagged with their reason: " + hits[0][:120]) if hits else
      "FAIL 4. no finding explains the duplicate page views (cumulative list only, no update list)")
for w in wrong:
    print("FAIL events reported as lacking the full consent, although the cumulative list is sent: " + w[:120])
sys.exit(0 if hits and lead and not wrong else 1)
