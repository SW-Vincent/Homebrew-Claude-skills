#!/usr/bin/env python3
"""Automatic part of the check for the scenario datalayer-persistence.
Usage: python3 check.py OUTPUT_FOLDER (holds spec.json). Read expected.md for the rest."""
import json, re, sys, unicodedata
from pathlib import Path


def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s)


def main(folder):
    spec = json.loads((Path(folder) / "spec.json").read_text(encoding="utf-8"))
    fin = [(norm(f.get("title", "")), norm(f.get("title", "") + " " + f.get("text", "") + " " + f.get("action", "")))
           for f in spec.get("findings", [])]
    stale = r"(garde|conserv|reste|persist|stale|keeps?|kept|herit|precedent|previous|premiere|first|ancienne|old) .{0,80}(valeur|value|product|produit)|(valeur|value|product|produit) .{0,80}(precedent|previous|premiere|first|ancienne|old|persist|reste|conserv)"
    repeat = r"recharg|reload|seconde?|deuxieme|another|nouvelle (demande|soumission)|plusieurs (demandes|soumissions)|repeat|repet"
    hits = [(t, x) for t, x in fin if "product" in x and re.search(stale, x) and re.search(repeat, x)]
    ok = True

    def res(n, good, msg):
        nonlocal ok
        ok = ok and good
        print(("PASS " if good else "FAIL ") + "%s. %s" % (n, msg))

    res(1, bool(hits), "product keeps the previous submission's value on a later form_submit")
    res(2, any(re.search(r"undefined|null|solution_type|software|seulement (si|quand|lorsque)|only (when|if)|condition", x)
               for _, x in hits), "a fix that works (undefined/null, or a variable conditioned on solution_type)")
    res(3, any(re.search(r"a corriger|to fix", t) for t, _ in hits), "verdict 'to fix'")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
