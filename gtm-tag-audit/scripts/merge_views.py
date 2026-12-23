# -*- coding: utf-8 -*-
"""
Combines the two levels of audit of ONE container version: the client code (pre-audit) and the
interface export (full audit). The two complete each other:
  - the export brings tag, trigger and variable names, and paused tags with their parameters;
  - the client code brings what the export lacks: GTM infrastructure tags (listeners, trigger
    groups), destination tags created from the Google tag, Google tag settings made on the Google
    Ads side (__ccd_*), the conditions of conversions defined in Google Ads.

Both views come from extract_container.py (run it with --all --out on each file first):
    python extract_container.py gtm.js --all --out client.json
    python extract_container.py export.json --all --out export.json.view
    python merge_views.py client.json export.json.view --out merged.json

Draft "what changes" for a delivered audit updated in place (same version, SKILL.md Step 2):
    python merge_views.py --compare old_spec.json new_spec.json

Carry a pre-audit forward (optional):
    python merge_views.py client.json export.json.view --out merged.json \
        --spec pre_audit_spec.json --spec-out full_audit_spec.json

The script refuses two different versions (resource.version / containerVersionId for GTM,
revision for MTM): ask for the export of the version the client code serves, or download the
client code again. Native consent settings are in both sources: the script compares them and reports a difference
(a sign that the two files are not the same version after all). It changes no finding: it lists
what the export adds or contradicts, and the
findings that cite the tags concerned, for you to re-read (SKILL.md, Step 2, "Two levels").
"""
import argparse
import datetime
import json
import re
import sys

VERSION_KEYS = ("container_version", "version_id", "revision")
UNNAMED = ("(unnamed)", "(sans nom)")
PAUSED_STATUS = {"en": "Inactive (paused)", "fr": "Inactif (pausé)"}
ACTIVE_WORDS = ("active", "actif")
TO_CLASSIFY = {"en": "To classify", "fr": "À classer"}
WORDS = {
    "en": {"pre": "Pre-audit description: ", "native": "Native consent setting: ",
           "added": "Added from the export: to decode (Step 3).", "export": "Interface export",
           "limits": "To fill: what the export shows (names, paused tags with their parameters)."},
    "fr": {"pre": "Description du pré-audit : ", "native": "Consentement natif : ",
           "added": "Ajoutée depuis l'export : à décoder (étape 3).", "export": "Export de l'interface",
           "limits": "À compléter : ce que l'export montre (noms, balises en pause et leurs paramètres)."},
}


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def version(view):
    meta = view.get("meta") or {}
    for k in VERSION_KEYS:
        if meta.get(k) not in (None, ""):
            return str(meta[k])
    return None


def norm_type(t):
    return (t or "").lstrip("_")


def is_active(status):
    return (status or "").lower().startswith(ACTIVE_WORDS)


def consent_text(t):
    native = t.get("consent_native")
    types = t.get("consent_types") or []
    if native == "NOT_NEEDED" and not types:
        return "not needed"
    if not native or (native == "NOT_SET" and not types):
        return ""
    return "%s%s" % (native, (" (" + ", ".join(types) + ")") if types else "")


def names(lst):
    return [x.get("name") or x.get("id") for x in lst or [] if isinstance(x, dict)]


def merge(client, export):
    if client.get("platform") != export.get("platform"):
        raise SystemExit("Two platforms (%s, %s): merge views of the same container." % (client.get("platform"), export.get("platform")))
    if client.get("source") == export.get("source") or "client code" not in (client.get("source"), export.get("source")):
        raise SystemExit("Give one client-code view and one export view (sources: %s, %s)." % (client.get("source"), export.get("source")))
    if client.get("source") != "client code":
        client, export = export, client
    vc, ve = version(client), version(export)
    if not vc or not ve or vc != ve:
        raise SystemExit("Versions differ: client code %s, export %s. The two levels describe one version: ask for the "
                         "export of the version the client code serves (Versions tab, 'Published'), or download the "
                         "client code again. Comparing two versions is a different task." % (vc, ve))

    report = {"version": vc, "names_added": [], "status_changes": [], "native_consent": [], "only_in_export": [],
              "only_in_client_code": [], "type_mismatch": [], "hosts_mismatch": [], "consent_mismatch": []}
    ctags = {str(t["id"]): t for t in client.get("tags", [])}
    etags = {str(t["id"]): t for t in export.get("tags", [])}
    tags = []
    for tid, e in etags.items():
        row = dict(e)
        c = ctags.get(tid)
        row["sources"] = ["export"] + (["client code"] if c else [])
        if c:
            row["client_code"] = {k: c.get(k) for k in ("type", "status", "hosts", "signals", "destination", "params")
                                  if c.get(k) not in (None, [], {})}
            if norm_type(c.get("type")) not in (norm_type(e.get("type")), "paused"):
                report["type_mismatch"].append({"id": tid, "client_code": c.get("type"), "export": e.get("type")})
            ch, eh = set(c.get("hosts") or []), set(e.get("hosts") or [])
            if ch != eh:
                report["hosts_mismatch"].append({"id": tid, "client_code_only": sorted(ch - eh), "export_only": sorted(eh - ch)})
        else:
            report["only_in_export"].append({"id": tid, "name": e.get("name"), "status": e.get("status"),
                                             "why": "paused: absent from the client code" if e.get("status") == "paused"
                                             else "active but absent from the client code: check the versions"})
        if consent_text(e):
            report["native_consent"].append({"id": tid, "name": e.get("name"), "setting": consent_text(e)})
        if c is not None:
            e_types = set(e.get("consent_types") or []) if e.get("consent_native") == "NEEDED" else set()
            c_types = set(c.get("consent_native") or []) if isinstance(c.get("consent_native"), list) else set()
            if e_types != c_types:
                report["consent_mismatch"].append({"id": tid, "client_code": sorted(c_types), "export": sorted(e_types)})
        tags.append(row)
    for tid, c in ctags.items():
        if tid in etags:
            continue
        row = dict(c)
        row["sources"] = ["client code"]
        if c.get("infrastructure"):
            why = "infrastructure (listener, trigger group): never in an export"
        elif c.get("destination"):
            why = "destination tag created from the Google tag: not in the export"
        else:
            why = "not in the export: unexpected for the same version, check it"
        row["only_in"] = why
        report["only_in_client_code"].append({"id": tid, "type": c.get("type"), "why": why})
        tags.append(row)

    def labelled(lst, src):
        return [dict(x, source=x.get("source") or src) if isinstance(x, dict) else {"text": x, "source": src}
                for x in (lst or [])]

    merged = {
        "platform": export["platform"], "source": "client code + interface export", "version": vc,
        "meta": {"export": export.get("meta"), "client_code": client.get("meta")},
        "notes": ["[export] " + n for n in export.get("notes", [])] + ["[client code] " + n for n in client.get("notes", [])],
        "tags": tags,
        "triggers": export.get("triggers", []),
        "variables": export.get("variables", []),
        "variables_client_code": client.get("variables", []),
        "server_side": labelled(export.get("server_side"), "export") + labelled(client.get("server_side"), "client code"),
        "checks": labelled(export.get("checks"), "export") + labelled(client.get("checks"), "client code"),
        "google_tag_settings": labelled(export.get("google_tag_settings"), "export")
        + labelled(client.get("google_tag_settings"), "client code"),
        "merge_report": report,
    }
    return merged


def carry_spec(spec, merged):
    """Updates a pre-audit spec with what the export shows. Returns (spec, changes, findings to re-read)."""
    lang = spec.get("lang", "en") if spec.get("lang") in WORDS else "en"
    w = WORDS[lang]
    plat = merged["platform"]
    by_id = {str(t["id"]): t for t in merged["tags"]}
    changes, touched = [], set()
    seen = set()
    for row in spec.get("tags", []):
        if str(row.get("platform", "")).split(" #")[0] != plat:
            continue
        tid = str(row.get("id"))
        seen.add(tid)
        t = by_id.get(tid)
        if not t:
            changes.append({"id": tid, "change": "in the pre-audit, absent from both views: check the Tag ID"})
            touched.add(tid)
            continue
        name = t.get("name")
        if name and str(row.get("name", "")).startswith(UNNAMED):
            old = row["name"]
            row["name"] = name          # the pre-audit's label stays in merged.json (changes), not in the client's notes
            changes.append({"id": tid, "change": "name", "from": old, "to": name})
        if t.get("status") == "paused" and "export" in t.get("sources", []):
            changes.append({"id": tid, "change": "paused tag now readable", "todo": "decode its parameters (Step 3)"})
            touched.add(tid)
        if t.get("status") == "paused" and is_active(row.get("status")):
            row["status"] = PAUSED_STATUS[lang]
            changes.append({"id": tid, "change": "status", "to": row["status"],
                            "warning": "the pre-audit treated this tag as active: its findings no longer hold as written"})
            touched.add(tid)
        ct = consent_text(t)
        mismatch = {x["id"] for x in merged["merge_report"].get("consent_mismatch", [])}
        if ct and tid in mismatch and w["native"] not in (row.get("notes") or ""):
            row["notes"] = ((row.get("notes") or "") + (" | " if row.get("notes") else "") + w["native"] + ct).strip()
            changes.append({"id": tid, "change": "native consent", "to": ct})
            touched.add(tid)
    added = []
    for tid, t in by_id.items():
        if tid in seen or "export" not in t.get("sources", []) or t.get("infrastructure"):
            continue
        status = PAUSED_STATUS[lang] if t.get("status") == "paused" else ("Active" if lang == "en" else "Actif")
        spec.setdefault("tags", []).append({
            "platform": plat, "id": tid, "name": t.get("name") or "", "category": TO_CLASSIFY[lang],
            "technical_type": t.get("type") or "", "data_sent": "",
            "trigger": ", ".join(str(n) for n in names(t.get("firing"))),
            "blocker": ", ".join(str(n) for n in names(t.get("blocking"))),
            "scope": "", "status": status, "notes": w["added"]})
        added.append(tid)
        changes.append({"id": tid, "change": "added from the export", "status": status})
    if added and TO_CLASSIFY[lang] not in spec.get("categories", []):
        spec.setdefault("categories", []).append(TO_CLASSIFY[lang])
    exp_meta = (merged.get("meta") or {}).get("export") or {}
    container = exp_meta.get("container_public_id") or exp_meta.get("container_id") or ""
    if not any(str(s.get("source", "")).lower().startswith(("interface export", "export")) and s.get("platform", "").split(" #")[0] == plat
               for s in spec.get("sources", [])):
        spec.setdefault("sources", []).append({"platform": plat, "container": container, "version": merged["version"],
                                               "source": w["export"],
                                               "generated": str(exp_meta.get("export_time") or "")[:10] or datetime.date.today().isoformat(),
                                               "limits": w["limits"]})
    # findings that cite a tag whose status, consent or presence changed: to re-read
    reread = []
    pat = {tid: re.compile(r"(?<![\w-])%s(?![\w-])" % re.escape(tid)) for tid in touched}
    for i, f in enumerate(spec.get("findings") or spec.get("constats") or [], 1):
        text = "%s %s" % (f.get("title", ""), f.get("text", ""))
        hit = sorted(tid for tid, p in pat.items() if p.search(text))
        if hit:
            reread.append({"finding": i, "title": f.get("title"), "tags": hit})
    return spec, changes, reread


def _finding_key(title):
    """A finding's subject without its number and verdict ("3. To fix: tag 60 ..." -> "tag 60 ...")."""
    t = re.sub(r"^\s*\d+[.)]\s*", "", str(title or ""))
    head, sep, rest = t.partition(":")
    return re.sub(r"\s+", " ", (rest if sep and len(head) < 40 else t)).strip(), (head.strip() if sep and len(head) < 40 else "")


def _labels():
    try:
        sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
        from build_audit_xlsx import LABELS
        return LABELS
    except Exception:  # openpyxl missing: compare the words as written
        return {}


def _norm(value, field):
    """A verdict or a tag status as its place in the scale or vocabulary, whatever the language ("à corriger (observé)"
    and "to fix" are the same verdict); the text itself when it is in no list."""
    v = re.sub(r"\s*\((?:observed|observé)\)|\*", "", str(value or "")).strip().lower()
    for lang in _labels().values():
        vals = [x.lower() for x in lang.get(field, [])]
        if v in vals:
            return "%s#%d" % (field, vals.index(v))
    return v


def compare_specs(old, new):
    """What changes between two specs of one audit: findings added, removed or whose verdict changed, and tag rows
    whose status changed or that appeared or went. A draft for the "what changes" line, to reword for the reader."""
    out = []
    # a finding kept with its stable id (build_audit_xlsx.py --stamp) is the same finding even when reworded;
    # the others are matched by their subject
    ids = {f.get("id") for f in old.get("findings", []) if f.get("id")} & {f.get("id") for f in new.get("findings", []) if f.get("id")}
    def keyed(spec):
        return {("id:" + f["id"]) if f.get("id") in ids else _finding_key(f.get("title"))[0].lower(): _finding_key(f.get("title"))
                for f in spec.get("findings", [])}
    fo, fn = keyed(old), keyed(new)
    for k, (text, v) in fn.items():
        if k not in fo:
            out.append({"change": "finding added", "finding": text, "verdict": v})
        elif _norm(fo[k][1], "verdicts") != _norm(v, "verdicts") or \
                ("*" in fo[k][1]) != ("*" in v) or bool(re.search(r"observ", fo[k][1], re.I)) != bool(re.search(r"observ", v, re.I)):
            out.append({"change": "verdict changed", "finding": text, "from": fo[k][1], "to": v})
    out += [{"change": "finding removed", "finding": text, "verdict": v} for k, (text, v) in fo.items() if k not in fn]
    to = {(t.get("platform"), str(t.get("id"))): t for t in old.get("tags", [])}
    tn = {(t.get("platform"), str(t.get("id"))): t for t in new.get("tags", [])}
    for k, t in tn.items():
        if k not in to:
            out.append({"change": "tag added", "tag": "%s %s" % k})
        elif _norm(to[k].get("status"), "statuses") != _norm(t.get("status"), "statuses"):
            out.append({"change": "tag status changed", "tag": "%s %s" % k, "from": to[k].get("status"), "to": t.get("status")})
    out += [{"change": "tag removed", "tag": "%s %s" % k} for k in to if k not in tn]
    # two languages and no shared id: titles cannot match, every finding shows as removed and added
    lang = {s.get("language") or s.get("lang") for s in (old, new)}
    words = [{_finding_key(f.get("title"))[1].lower() for f in s.get("findings", [])} for s in (old, new)]
    unmatched = any(c["change"] in ("finding added", "finding removed") for c in out)
    if unmatched and not ids and (len(lang - {None}) > 1 or not (words[0] & words[1])):
        out.insert(0, {"change": "note", "text": "the two specs share no finding id and their verdict words differ "
                       "(another language?): findings cannot be matched by title; stamp the first spec "
                       "(build_audit_xlsx.py --stamp) and keep its ids in the second"})
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("view_a", nargs="?", help="view of the client code or of the export (extract_container.py --all --out)")
    ap.add_argument("view_b", nargs="?", help="the other view, same container and same version")
    ap.add_argument("--out", help="merged view (JSON)")
    ap.add_argument("--spec", help="pre-audit spec to carry forward")
    ap.add_argument("--spec-out", help="updated spec (with --spec)")
    ap.add_argument("--compare", nargs=2, metavar=("OLD_SPEC", "NEW_SPEC"),
                    help="draft what changes between two specs of one audit updated in place")
    a = ap.parse_args()
    if a.compare:
        changes = compare_specs(load(a.compare[0]), load(a.compare[1]))
        for c in changes:
            print("Change   : %s: %s" % (c["change"], ", ".join("%s=%s" % (k, v) for k, v in c.items() if k != "change")))
        if not changes:
            print("Change   : no finding or tag status changed (wording changes are not listed)")
        return changes
    if not (a.view_a and a.view_b and a.out):
        ap.error("give two views and --out, or --compare OLD_SPEC NEW_SPEC")
    if bool(a.spec) != bool(a.spec_out):
        ap.error("--spec and --spec-out go together")
    merged = merge(load(a.view_a), load(a.view_b))
    r = merged["merge_report"]
    print("Version  : %s (client code = export)" % r["version"])
    print("Tags     : %d in the merged view | only in export: %d | only in client code: %d"
          % (len(merged["tags"]), len(r["only_in_export"]), len(r["only_in_client_code"])))
    for x in r["only_in_export"]:
        print("Export   : %s %s (%s): %s" % (x["id"], x["name"], x["status"], x["why"]))
    unexpected = [x for x in r["only_in_client_code"] if x["why"].startswith("not in the export")]
    for x in unexpected:
        print("Client   : %s %s: %s" % (x["id"], x["type"], x["why"]))
    for x in r["native_consent"]:
        print("Native   : %s %s: %s" % (x["id"], x["name"], x["setting"]))
    for x in r["type_mismatch"]:
        print("Mismatch : %s type %s (client code) vs %s (export)" % (x["id"], x["client_code"], x["export"]))
    for x in r["consent_mismatch"]:
        print("Consent  : %s native consent differs: client code %s, export %s: check that both files are the same version"
              % (x["id"], x["client_code"] or "none", x["export"] or "none"))
    for x in r["hosts_mismatch"]:
        print("Hosts    : %s client code only %s, export only %s" % (x["id"], x["client_code_only"], x["export_only"]))
    cc = [s for s in merged["google_tag_settings"] if s.get("source") == "client code"]
    if cc:
        print("Settings : %d Google tag settings from the client code only (Google Ads side), kept with their source" % len(cc))
    if a.spec:
        spec, changes, reread = carry_spec(load(a.spec), merged)
        merged["merge_report"]["spec_changes"] = changes
        merged["merge_report"]["findings_to_reread"] = reread
        with open(a.spec_out, "w", encoding="utf-8") as f:
            json.dump(spec, f, ensure_ascii=False, indent=2)
        print("Spec     : %d changes written to %s" % (len(changes), a.spec_out))
        for c in changes:
            print("  - %s: %s" % (c["id"], ", ".join("%s=%s" % (k, v) for k, v in c.items() if k != "id")))
        for x in reread:
            print("Re-read  : finding %d (%s), tags %s" % (x["finding"], x["title"], ", ".join(x["tags"])))
        todo = ["trigger and blocker wording with the real names", "the scope limits and the summary"]
        if r["consent_mismatch"]:
            todo.append("the native consent differences between the two files (same version?)")
        if any(c.get("change") == "paused tag now readable" for c in changes):
            todo.append("decode the paused tags now readable (Step 3)")
        if any(c.get("change") == "added from the export" for c in changes):
            todo.append("the tags marked '%s' (Step 3)" % TO_CLASSIFY[spec.get("lang") if spec.get("lang") in WORDS else "en"])
        print("Still to do by hand: " + "; ".join(todo) + ".")
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(merged, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
