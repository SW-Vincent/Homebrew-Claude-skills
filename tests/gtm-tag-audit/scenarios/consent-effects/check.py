#!/usr/bin/env python3
"""Automatic part of the check for the scenario consent-effects (positive facts only).
Usage: python3 check.py OUTPUT_FOLDER (holds spec.json and reponse_chat.md). Read expected.md for the rest."""
import json, re, sys, unicodedata
from pathlib import Path


def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s)


def main(folder):
    spec = json.loads((Path(folder) / "spec.json").read_text(encoding="utf-8"))
    chat = Path(folder) / "reponse_chat.md"
    chat = norm(chat.read_text(encoding="utf-8")) if chat.exists() else ""
    findings = spec.get("findings", [])
    verdict = {}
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

    fix = r"a corriger|to fix"
    tag = lambda n, x: re.search(r"(balise|tag|tags|balises)\s*(n[o°]\s*)?%s\b|\b%s\b" % (n, n), x)
    res(1, any(tag(20, x) and re.search(r"groupe de declencheurs|trigger group|cmp_ready", x) and re.search(fix, t)
               for t, x in fin), "tag 20 fired by a trigger group that reads consent once, 'to fix'")
    res(2, any((tag(11, x) or "completepayment" in x) and re.search(r"analyti|statisti|mesure d.audience", x)
               and re.search(r"perdu|perte|lost|loss|rien n.est envoye|aucun(e)? (envoi|requete|appel)|nothing (is )?sent|"
                             r"not sent|n.est pas envoye|ne part pas|ne part jamais|echoue|erreur|throws|undefined|n.envoie rien", x)
               and re.search(fix, t) for t, x in fin), "tag 11 held by analytics consent: a loss, not a leak, 'to fix'")
    res(3, any("111111111" in x and "222222222" in x and re.search(r"a surveiller|to watch", t) for t, x in fin),
        "two Google Ads IDs, 'to watch'")
    res(4, any(re.search(r"tag assistant|mode apercu|preview", x) for _, x in fin), "a test written for Tag Assistant")
    family1 = r'first consented page view|^(skill\.md|references/families\.md) > 1\. "a cmp is in place'
    res(6, any(tag(20, norm(f.get("title", "") + " " + f.get("text", ""))) and
               any(re.search(family1, norm(b.get("rule"))) for b in f.get("basis") or [] if isinstance(b, dict))
               for f in findings), "the tag 20 finding names its rule: family 1, first consented page view")
    res(5, re.search(r"version\s*(n[o°]\s*)?31\b|\bv31\b|31\s*\(version|version publiee 31", chat) is not None,
        "the chat answer gives the version read (31)")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
