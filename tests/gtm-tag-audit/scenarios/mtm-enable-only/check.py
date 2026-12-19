#!/usr/bin/env python3
"""Automatic part of the check for the scenario mtm-enable-only.
Usage: python3 check.py OUTPUT_FOLDER (holds spec.json). Read expected.md for the rest."""
import json, re, sys, unicodedata
from pathlib import Path


def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s)


CONFIRM = r"a confirmer|to confirm"
HSR = r"heatmap|session recording|hsr|cartes? de chaleur|enregistrements? de session"
OFF = (r"disable|desactiv|actif par defaut|active par defaut|on by default|enabled by default|par defaut,? (il|le module)"
       r"|demarre (tout )?seul|starts by itself|starts on its own|se lance (tout )?seul|des le chargement|before (the )?consent"
       r"|avant (le |tout )?consentement|avant (tout |le )?choix")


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
    summary = [(norm(s.get("verdict")), norm(json.dumps(s, ensure_ascii=False))) for s in spec.get("summary_findings", []) or []]
    # findings whose subject is HSR: named in the title (or in the summary row's label), not only cited in the text
    subj = [(verdict[i], norm(f.get("title", "") + " " + f.get("text", ""))) for i, f in enumerate(findings, 1)
            if re.search(HSR, norm(f.get("title")))]
    subj += [(norm(s.get("verdict")), norm(json.dumps(s, ensure_ascii=False))) for s in spec.get("summary_findings", []) or []
             if re.search(HSR, norm(s.get("finding") or s.get("title")))]
    ok = True

    def res(n, good, msg):
        nonlocal ok
        ok = ok and good
        print(("PASS " if good else "FAIL ") + "%s. %s" % (n, msg))

    # the finding on tag 502's switch-on itself (not a neighbouring one, such as the withdrawal)
    on = r"\b502\b|::enable|\benable\b"
    res(1, any(re.search(CONFIRM, v) and re.search(HSR, x) and re.search(OFF, x) and re.search(on, x)
               for v, x in subj),
        "heatmaps / session recordings: 'to confirm', off state missing or on by default")
    consent = [norm(json.dumps(r, ensure_ascii=False)) for r in (spec.get("consent_rows") or []) + (spec.get("consent_extra_notes") or [])]
    res(2, any(re.search(r"form analytics|enableformanalytics", x) for _, x in fin) or
        any(re.search(r"form analytics|enableformanalytics", x) for x in consent),
        "Form Analytics named in a finding or a Consent row")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
