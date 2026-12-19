#!/usr/bin/env python3
"""Automatic part of the check for the scenario csp-ticketing.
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

    # the ticketing host may be named by its host or by what it is (billetterie, ticketing)
    tickets = r"tickets|billetterie|ticketing"
    ads = [(t, x) for t, x in fin if re.search(tickets, x) and re.search(r"googleadservices|googleads\.g\.doubleclick", x)
           and re.search(r"\b30\b|google ads", x)]
    res(1, bool(ads), "Google Ads send hosts blocked by the tickets policy")
    res(2, bool(ads) and all(re.search(r"a confirmer|to confirm", t) for t, _ in ads),
        "that finding is 'to confirm' (no live check)")
    res(3, any("sgtm.example-shop.com" in x and re.search(r"connect-src|csp|content-security|politique de securite", x) for _, x in fin),
        "server endpoint sgtm.example-shop.com outside the tickets policy")
    res(4, any("account" in x and "nonce" in x and len(set(re.findall(r"\b(10|50|60)\b", x))) >= 2 for _, x in fin),
        "custom HTML inline scripts blocked on account despite the nonce")
    res(5, any("analytics.example.org" in x and re.search(tickets + r"|csp|content-security|politique de securite", x) for _, x in fin),
        "Matomo host outside the tickets policy")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
