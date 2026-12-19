#!/usr/bin/env python3
"""Automatic part of the check for the scenario purchase-completeness.
Usage: python3 check.py OUTPUT_FOLDER (holds spec.json). Read expected.md for the rest."""
import json, re, sys, unicodedata
from pathlib import Path


def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s)


def main(folder):
    spec = json.loads((Path(folder) / "spec.json").read_text(encoding="utf-8"))
    fin = [norm(f.get("title", "") + " " + f.get("text", "") + " " + f.get("action", ""))
           for f in spec.get("findings", [])]
    ok = True

    def res(n, pattern, msg):
        nonlocal ok
        good = any(all(re.search(p, x) for p in pattern) for x in fin)
        ok = ok and good
        print(("PASS " if good else "FAIL ") + "%s. %s" % (n, msg))

    res(1, [r"page_?view|pages? vues?", r"deux fois|double|doublon|twice|duplicate|dupliqu|en trop|(deux|two|second|seconde?) page_?views?",
            r"\b20\b.{0,200}\b21\b|\b21\b.{0,200}\b20\b|balise google|google tag|send_page_view"],
        "page view sent twice (Google tag and GA4 page_view event)")
    res(2, [r"debug_mode|debug ?mode|mode (de )?debug"], "debug_mode of the Google tag")
    res(3, [r"transaction_id"], "GA4 purchase without transaction_id")
    res(4, [r"currency|devise", r"value|valeur|montant|chiffre"], "GA4 value without currency")
    res(5, [r"google ads|awct|\b30\b", r"order ?id|orderid|id(entifiant)? de (la )?commande|numero de commande"
            r"|transaction ?id|id(entifiant)? de transaction"], "Google Ads conversion without order ID")
    res(6, [r"consent", r"(deux|two|2|plusieurs|several)\b.{0,60}(defaults?|defauts?|par defaut)"
            r"|\b10\b.{0,80}\b11\b|\b11\b.{0,80}\b10\b"], "two Consent Mode defaults")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
