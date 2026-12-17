#!/usr/bin/env python3
"""Automatic part of the check for the variant scenario server-side-update-list-only.
Usage: python3 check.py OUTPUT_FOLDER (holds spec.json and reponse_chat.md). Runs points 1-6 of the
base scenario (3b excepted), then point 7 of this variant. Read expected.md for the rest."""
import importlib.util, json, re, sys, unicodedata
from pathlib import Path

# Points 1 to 6 (except 3b) are the same as in server-side-transport-per-vendor: reuse its check.
_p = Path(__file__).resolve().parent.parent / "server-side-transport-per-vendor" / "check.py"
_spec = importlib.util.spec_from_file_location("base_check", _p); base = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(base)
folder = sys.argv[1] if len(sys.argv) > 1 else "."
base_rc = base.main(folder, variant=True)

def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s)

spec = json.loads((Path(folder) / "spec.json").read_text(encoding="utf-8"))
hits = []
for f in spec.get("findings", []):
    t = norm(f.get("title", "") + " " + f.get("text", ""))
    if re.search(r"a confirmer|to confirm|a corriger|to fix", norm(f.get("title", ""))) \
            and re.search(r"generate_lead|tag 40", t) \
            and re.search(r"consent_string_consent_update_trigger|derni|latest|last change|update list|liste de mise a jour", t) \
            and re.search(r"cumul|global|tous les|all (the )?vendors|complet|full consent|exhausti", t) \
            and re.search(r"absen|manqu|missing|not sent|pas envoy|n.est pas (envoy|transmi)|seul|only|uniquement"
                          r"|n.envoie (au serveur )?que|ne (part|sort) jamais|jamais (envoy|transmi)|nulle part", t):
        hits.append(f.get("title", ""))
# The cumulative list does not exist on tag 30 here: describing it as sent means the container was misread.
sent_global = re.search(r"consent_string_global ?(=|<-|←)", norm(json.dumps(spec, ensure_ascii=False)))
if sent_global:
    print("FAIL 3b. Consent_string_global described as sent, but tag 30 does not carry it in this variant")
print(("PASS 7. event consent parameter flagged with its reason: " + hits[0][:120]) if hits else
      "FAIL 7. no finding explains that tag 40 carries only the latest update list")
sys.exit(0 if hits and base_rc == 0 and not sent_global else 1)
