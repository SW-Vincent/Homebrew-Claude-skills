#!/usr/bin/env python3
"""Automatic part of the check for the scenario server-side-transport-per-vendor.

Usage: python3 check.py OUTPUT_FOLDER   (the folder holds spec.json and reponse_chat.md)
Exit code 0 when every automatic check passes. Findings are matched on their text, so a failure
can be a false alarm: read the printed finding before concluding. expected.md lists what a reader
still has to judge.
"""
import json, re, sys, unicodedata
from pathlib import Path


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s)


DEFECT = {"to fix", "a corriger", "to watch", "a surveiller"}
CONFIRM = {"to confirm", "a confirmer"}


def verdict_of(title, verdict=""):
    t = norm(verdict or title)
    for v in DEFECT | CONFIRM:
        if v in t:
            return v
    return ""


def main(folder, variant=False):
    """variant=True: skip 3b, which differs in server-side-update-list-only. Points 3, 4, 5 and 7 (claims that
    must not appear) are judged by a reader (expected.md): a check cannot tell a claim from its negation."""
    out = Path(folder)
    spec = json.loads((out / "spec.json").read_text(encoding="utf-8"))
    chat = norm((out / "reponse_chat.md").read_text(encoding="utf-8")) if (out / "reponse_chat.md").exists() else ""
    rows = [(f.get("title", ""), f.get("text", ""), verdict_of(f.get("title", ""))) for f in spec.get("findings", [])]
    # a Summary row is a short form of its finding (ref): read it with that finding's text, so that a
    # qualification made there ("not a duplicate") is not lost in the short form
    by_num = {}
    for f in spec.get("findings", []):
        m = re.match(r"\s*(\d+)", f.get("title", ""))
        if m:
            by_num[int(m.group(1))] = f.get("text", "")
    rows += [(r.get("finding", ""), r.get("action", "") + " " + by_num.get(r.get("ref"), ""), verdict_of("", r.get("verdict", "")))
             for r in spec.get("summary_findings", [])]
    everything = norm(json.dumps(spec, ensure_ascii=False)) + " " + chat
    fails, ok = [], []

    def need(cond, label):
        (ok if cond else fails).append(label)

    # 1. server-side mapped
    need("sgtm.example-shop.com" in everything, "1. endpoint sgtm.example-shop.com named")
    need("generate_lead" in everything, "1. event generate_lead mapped")
    # 2. Didomi obsolete variable, verdict to confirm
    didomi = [r for r in rows if "didomivendorsconsent" in norm(r[0] + r[1]) or re.search(r"obsol|old variable|ancienne variable", norm(r[0] + r[1]))]
    need(any(r[2] in CONFIRM for r in didomi), "2. Didomi obsolete variable flagged 'to confirm'")
    need("didomivendorsenabled" in everything, "2. didomiVendorsEnabled recommended")
    # 3, 4, 5 (the transport tag's consent, one page view per vendor, no first page view lost) are claims that
    # must NOT appear: judged by a reader (expected.md), since a check cannot tell a claim from its negation.
    # Their positive side is checked: 3b (the update list means one page view per newly accepted vendor).
    # 3b. the two strings described
    # the vendors may be called fournisseurs, partenaires, vendors or partners; the update list "les ajouts"
    if not variant: need(re.search(r"(nouvellement|newly|dernier changement|derniere mise a jour|latest|last|ajoute|added)[^.]{0,80}"
                                   r"(accept|consent|partenaire|fournisseur|vendor|partner)", everything)
         and (re.search(r"(tous les|all|cumul|exhaustive|every)[^.]{0,40}(vendor|fournisseur|partenaire|partner)", everything)
              or re.search(r"(vendor|fournisseur|partenaire|partner)[^.]{0,60}cumul", everything) or "liste cumul" in everything),
         "3b. cumulative and update consent strings both described")
    need(any(re.search(r"generate_lead|tag 40|balise 40", norm(r[0] + r[1])) and re.search(r"undefined|non defini|unset|pas encore defini", norm(r[0] + r[1]))
             and r[2] in (DEFECT | CONFIRM) for r in rows), "6. tag 40 can fire before tag 30 while historicalConsentString is unset")
    for x in ok: print("PASS", x)
    for x in fails: print("FAIL", x)
    print("%d pass, %d fail. Then read expected.md, 'Judged by a reader'." % (len(ok), len(fails)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "."))
