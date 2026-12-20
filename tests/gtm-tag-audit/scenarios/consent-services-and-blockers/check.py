#!/usr/bin/env python3
"""Automatic part of the check for the scenario consent-services-and-blockers.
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

    res(1, [r"google ads|\b30\b|\b31\b", r"facebookpixel|\bmeta\b"], "Google Ads waiting for the Meta service")
    res(2, [r"\bga4\b|\b21\b", r"googleads|service google ads|google ads service"], "GA4 waiting for the Google Ads service")
    res(3, [r"\b50\b|bloqueur|blocker", r"gtm\.click|linkclick|clic sur (un )?lien|link click|autre evenement|another event"
            r"|meme evenement|same event", r"jamais|never|ne s.appliqu|ne bloque|n.agi|inoperan|sans effet|aucun effet"],
        "blockers of tag 50 never apply")
    res(4, [r"your_tag_id"], "placeholder ID")
    res(5, [r"preprod\.example-shop\.com"], "test host")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
