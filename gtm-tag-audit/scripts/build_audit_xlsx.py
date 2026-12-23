# -*- coding: utf-8 -*-
"""
Excel workbook generator for tag management audits (GTM, Matomo Tag Manager,
Tag Commander, one or several tools on the same site).

The workbook language follows the user's language: set "lang" to "en" (default)
or "fr" in the spec. Cell contents (names, notes, statuses) must be written in
that same language by the caller.

CLI:
    python build_audit_xlsx.py spec.json output.xlsx [--csv tags.csv] [--stamp]
        # --csv: the Tags table, normalised; --stamp: writes into spec.json the skill version and the
        # fingerprint of the section each finding's basis names (see "findings" below)
    python build_audit_xlsx.py --recheck spec.json [spec.json ...]
        # lists the findings whose rule has changed or disappeared in this copy of the skill since stamping

Import:
    from build_audit_xlsx import build_workbook
    build_workbook(spec_dict, "output.xlsx")

After generation ALWAYS run the recalculation (formulas have no cached value
until then):
    python /mnt/skills/public/xlsx/scripts/recalc.py output.xlsx

--------------------------------------------------------------------
Spec schema (full example: references/example_spec.json)

{
  "lang": "en" | "fr",
  "title": str, "subtitle": str, "method_note": str,
  "sources": [                        # one row per source read (Summary sheet): each audited container,
    {"platform": "GTM", "container": str, "version": str,       # then any other code that decides what
     "source": "Client code" | "Interface export" | "API export"  # loads or how consent reaches it
               | "Page HTML" | "Pixel code" | ...,              # (the page, a Shopify custom pixel...)
     "generated": str, "limits": str}
  ],
  "scope_limits": [str, ...],         # optional: frame of the audit, shown at the top of the Summary
                                      # and of the Findings sheet: what was read, what was tested,
                                      # what could not be seen (limits are framing, not findings)
  "summary_findings": [               # optional: opens the Summary sheet, what a reader needs first
    {"finding": str, "verdict": str, "action": str, "where": str, "ref": int, "highlight": bool}
    # "ref": number of the finding (1 = first of "findings") whose detail this row summarises:
    # the Detail cell then names it and links to it in the Findings sheet; "where" is added after
    # one row per finding: verdict on the single scale, rows in its order (checked):
    #   en: to fix | to decide | to watch | to confirm | to exclude | OK
    #   fr: à corriger | à arbitrer | à surveiller | à confirmer | à exclure | OK
    #   each may end with "*" or " (observed)" / " (observé)"; for another language, give the six
    #   words in that order in "verdict_scale" (and "observed_label" for the word "observed")
    # the action and who takes it, the sheet where the detail is
  ],
  "kpis": [                           # qualitative key figures, added AFTER the 4 automatic ones
    {"label": str, "value": str|int, "formula": str|None}
    # "formula" may use {ID} {PLATFORM} {CATEGORY} {STATUS}: replaced by the ranges of the
    # Tags sheet (e.g. "=COUNTIF({CATEGORY},\"Google Ads\")").
  ],
  "platforms": [str, ...],            # optional: display order (default: order of appearance in tags)
  "inactive_unknown": [str, ...],     # optional: platforms whose source cannot show inactive tags
                                      # (e.g. MTM read from client code): shown "unknown", never 0
  "categories": [str, ...],           # categories / destinations, in display order
  "tags": [                           # Tags sheet, one row per tag
    {"platform": str, "id": str, "name": str, "category": str, "technical_type": str,
     "data_sent": str, "trigger": str, "blocker": str, "scope": str, "status": str, "notes": str,
     "vendor_id": str, "consent": str}  # optional, shown as two last columns when any tag has them:
                                      # the vendor's ID (pixel, measurement ID, conversion label) and
                                      # what holds the tag until consent, in one sentence (in a pre-audit,
                                      # "not determinable from the client code*" rather than empty)
  ],
  # Status vocabulary (use the words of the chosen language):
  #   en: Active | Active (scheduled) | Inactive (paused) | Inactive (expired) | Inactive (never launched)
  #   fr: Actif | Actif (planifié) | Inactif (pausé) | Inactif (expiré) | Inactif (jamais lancé)
  "consent_rows": [                   # Consent sheet: one row per mechanism and per platform
    [platform, type, source, behaviour, initialisation, update], ...
  ],
  "consent_extra_notes": [str, ...],
  "consent_asterisk_note": str,       # optional legend text (default provided). Any consent value
                                      # ending with "*" displays the legend automatically.
  "findings": [ {"title": str, "text": str, "highlight": bool,     # ("constats" still accepted)
                 "basis": [{"rule": str, "script": str}], "id": str} ],
                                      # id (optional, not shown): the finding's stable identifier, "f-" and six
                                      # hex digits. --stamp gives one to each finding that has none; keep it when
                                      # the audit is redone or findings are added, reordered or renumbered, so that
                                      # notes and follow-ups written elsewhere still point to the same finding.
                                      # basis (optional, not shown in the workbook): what the finding rests
                                      # on in this skill. "rule": the file and the exact heading of the
                                      # section applied, "SKILL.md > Step 7. Method: evidence and verdicts"
                                      # or "references/families.md > Several IDs of one vendor" (checked;
                                      # a heading used twice in a file is preceded by its parent's);
                                      # "script": the Checks or Note line it starts from, if any.
                                      # --stamp adds "skill_version" to the spec and a "fingerprint" of
                                      # the section's text to each rule, so that --recheck can tell later
                                      # which findings rest on a rule that has changed since.
  "server_side": [                    # optional: adds a 4th sheet, one row per hit sent to a server endpoint
    {"platform": str, "endpoint": str, "tag_id": str, "event": str, "parameters": str,
     "user_data": str, "notes": str,
     # optional, for a server container (one row per incoming hit, then per outgoing request): when any row has
     # one of these, the sheet shows them as columns and its title and note describe a server container's flows
     "direction": str,                # "incoming" / "outgoing" ("entrant" / "sortant")
     "destination": str,              # outgoing: the vendor host or API; incoming: the client that claims it
     "consent": str}                  # what decides whether this flow leaves (trigger, blocker, Consent Mode)
  ],
  "live_test": {                      # optional: adds a "Live test" sheet (real-conditions check)
    "context": str,                   # date, browser, starting state, how events were simulated
    "columns": [str, ...],            # one column per destination (server endpoint, vendors, analytics)
    "column_groups": [{"label": str, "span": int}, ...],   # optional header above the columns,
                                      # e.g. "sent by the server" / "sent by tags in the browser"
    "rows": [                         # one row per step tested
      {"step": str, "consent": str, "cells": [str, ...], "notes": str}
    ],                                # "cells": one value per column (what left, from where, or "-")
    "legend": str                     # optional: how to read the cells
  }
}

The spec is checked before anything is written: a status outside the vocabulary, a tag
category missing from "categories", a tag without platform or id, or a consent row that
does not have 6 cells stops the build with the list of problems (otherwise the totals of
the Summary sheet would silently disagree). Texts starting with "=" are written as text,
never as formulas.
--------------------------------------------------------------------
"""
import difflib
import hashlib
import json
import math
import re
import sys
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

FONT_NAME = "Arial"
MAX_ROW = 2000  # formula ranges cover rows 2..2000 of the Tags sheet
TAGS_SHEET = "Tags"  # same name in every language: formulas refer to it

HEADER_FILL = PatternFill(start_color="1F3864", end_color="1F3864", fill_type="solid")
HEADER_FONT = Font(name=FONT_NAME, size=10, bold=True, color="FFFFFF")
TITLE_FONT = Font(name=FONT_NAME, size=14, bold=True, color="1F3864")
SUBTITLE_FONT = Font(name=FONT_NAME, size=10, italic=True, color="595959")
SECTION_FONT = Font(name=FONT_NAME, size=12, bold=True, color="1F3864")
BODY_FONT = Font(name=FONT_NAME, size=10)
BOLD_BODY_FONT = Font(name=FONT_NAME, size=10, bold=True)
WRAP_TOP = Alignment(wrap_text=True, vertical="top")
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
THIN = Side(style="thin", color="D9D9D9")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
ACTIVE_FILL = PatternFill(start_color="E4F3E4", end_color="E4F3E4", fill_type="solid")
INACTIVE_FILL = PatternFill(start_color="FCE4E4", end_color="FCE4E4", fill_type="solid")
ANOMALY_FILL = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")

# Fixed order of the Tags sheet columns (formulas refer to them by letter): key -> letter
COLUMN_KEYS = ["platform", "id", "name", "category", "technical_type", "data_sent",
               "trigger", "blocker", "scope", "status", "notes"]
COLUMN_LETTERS = dict(zip(COLUMN_KEYS, "ABCDEFGHIJK"))
EXTRA_KEYS = ["vendor_id", "consent"]  # optional, after Notes, so the letters above never move
RANGE = {
    "{ID}": "%s!$B$2:$B$%d" % (TAGS_SHEET, MAX_ROW),
    "{PLATFORM}": "%s!$A$2:$A$%d" % (TAGS_SHEET, MAX_ROW),
    "{CATEGORY}": "%s!$D$2:$D$%d" % (TAGS_SHEET, MAX_ROW),
    "{STATUS}": "%s!$J$2:$J$%d" % (TAGS_SHEET, MAX_ROW),
}

LABELS = {
    "en": {
        "sheet_summary": "Summary", "sheet_consent": "Consent", "sheet_findings": "Findings",
        "finding_ref": "Findings sheet → %s", "inactive_unknown": "unknown",
        "inactive_unknown_note": "Unknown: the source does not show this platform's inactive tags (%s).",
        "kpi_inactive_partial": " (excluding %s: unknown)",
        "default_title": "Tag management audit",
        "default_method": "Method: static reading of the containers (tags, triggers, blockers, scopes). "
                          "To be confirmed in the Preview/Debug mode of each tool on the live site.",
        "scope_section": "Scope and limits of the audit",
        "essentials_section": "In short: verdicts and actions",
        "essentials_headers": ["Finding", "Verdict", "Action", "Detail"],
        "sources_section": "Scope of the analysis and source limits",
        "sources_headers": ["Platform", "Container", "Version", "Source", "Date", "Limits of this source"],
        "kpi_section": "Key figures",
        "kpi_total": "Total number of tags analysed (excluding infrastructure tags)",
        "kpi_active": "Number of active tags",
        "kpi_inactive": "Number of inactive tags (paused, expired, never launched)",
        "kpi_platforms": "Number of platforms analysed",
        "by_platform": "Breakdown by platform", "by_platform_headers": ["Platform", "Tags", "Active", "Inactive"],
        "total": "Total",
        "by_category": "Active tags by destination / category (all platforms; inactive tags not counted)",
        "by_category_headers": ["Category / Destination", "Active tags"],
        "tags_headers": ["Platform", "Tag ID", "Tag name / Destination", "Category", "Technical type",
                         "Event / Data sent", "Trigger", "Blocker(s) / Exceptions", "Scope (Tag Commander)",
                         "Status", "Notes"],
        "tags_extra_headers": ["Vendor ID", "What holds it until consent"],
        "consent_title": "Consent: mechanism detected, per platform",
        "consent_headers": ["Platform", "Mechanism / consent type", "Source (CMP or configuration)", "Behaviour",
                            "Initialisation (Default / configuration)", "Update (Update / after choice)"],
        "consent_extra": "Additional settings:",
        "findings_title": "Findings and points of attention (static analysis)",
        "findings_title_live": "Findings and points of attention (containers and live test)",
        "asterisk": "* Verdict based on the container alone, without a real test. Consent (and Consent Mode) is often "
                    "handled upstream by the cookie banner: confirm with a test (network requests before and after "
                    "the choice in the banner).",
        "sheet_server": "Server-side",
        "server_title": "Hits sent to a server-side tagging endpoint (what leaves the browser)",
        "server_headers": ["Platform", "Server endpoint", "Tag ID", "Event / hit", "Parameters sent",
                           "User-provided data", "Notes"],
        "sheet_live": "Live test",
        "live_title": "Real-conditions check: what left the browser, step by step and per destination",
        "live_headers": ["Step tested", "Consent state"], "live_notes": "Notes / verdict",
        "server_title_flows": "Flows of the server-side tagging container: incoming hits, then outgoing requests",
        "server_headers_flows": ["Platform", "Direction", "Server endpoint", "Tag / client ID", "Event / hit",
                                 "Destination", "Parameters sent", "User-provided data", "Consent", "Notes"],
        "server_note_flows": "Incoming: the hits the clients receive (from the web container). Outgoing: what each server "
                             "tag sends, server to server unless a pixel is returned to the browser. Read in the export "
                             "unless the server preview was seen.",
        "server_note": "What the server then does with these hits (vendors it forwards to, consent rules, enrichment) "
                       "is not visible from the web container: it needs the server container export or its preview.",
        "active_prefix": "Active", "inactive_prefix": "Inactive",
        "statuses": ["Active", "Active (scheduled)", "Inactive (paused)", "Inactive (expired)",
                     "Inactive (never launched)"],
        "verdicts": ["to fix", "to decide", "to watch", "to confirm", "to exclude", "OK"], "observed": "observed",
        "too_many": "More than %d tags: raise MAX_ROW in the script.",
    },
    "fr": {
        "sheet_summary": "Synthèse", "sheet_consent": "Consentement", "sheet_findings": "Constats",
        "finding_ref": "Onglet Constats → %s", "inactive_unknown": "inconnu",
        "inactive_unknown_note": "Inconnu : la source ne montre pas les tags inactifs de cette plateforme (%s).",
        "kpi_inactive_partial": " (hors %s : inconnu)",
        "default_title": "Audit de tag management",
        "default_method": "Méthode : lecture statique des conteneurs (tags, déclencheurs, bloqueurs, périmètres). "
                          "À confirmer en mode Aperçu/Debug de chaque outil sur le site réel.",
        "scope_section": "Cadre et limites de l'audit",
        "essentials_section": "L'essentiel : verdicts et actions",
        "essentials_headers": ["Constat", "Verdict", "Action", "Détail"],
        "sources_section": "Périmètre de l'analyse et limites des sources",
        "sources_headers": ["Plateforme", "Conteneur", "Version", "Source", "Date", "Limites de cette source"],
        "kpi_section": "Chiffres clés",
        "kpi_total": "Nombre total de tags analysés (hors tags d'infrastructure)",
        "kpi_active": "Nombre de tags actifs",
        "kpi_inactive": "Nombre de tags inactifs (pausés, expirés, jamais lancés)",
        "kpi_platforms": "Nombre de plateformes analysées",
        "by_platform": "Répartition par plateforme", "by_platform_headers": ["Plateforme", "Tags", "Actifs", "Inactifs"],
        "total": "Total",
        "by_category": "Tags actifs par destination / catégorie (toutes plateformes ; tags inactifs non comptés)",
        "by_category_headers": ["Catégorie / Destination", "Tags actifs"],
        "tags_headers": ["Plateforme", "ID Tag", "Nom du tag / Destination", "Catégorie", "Type technique",
                         "Événement / Données envoyées", "Déclencheur", "Bloqueur(s) / Exceptions",
                         "Périmètre (Tag Commander)", "Statut", "Remarques particulières"],
        "tags_extra_headers": ["ID chez le fournisseur", "Ce qui le retient jusqu'au consentement"],
        "consent_title": "Consentement : configuration détectée, par plateforme",
        "consent_headers": ["Plateforme", "Mécanisme / type de consentement", "Source (CMP ou configuration)",
                            "Comportement", "Initialisation (Default / configuration)", "Mise à jour (Update / après choix)"],
        "consent_extra": "Paramètres complémentaires :",
        "findings_title": "Constats et points d'attention (analyse statique)",
        "findings_title_live": "Constats et points d'attention (conteneurs et test réel)",
        "asterisk": "* Verdict établi depuis le conteneur seul, sans test réel. Le consentement (et le Consent Mode) est "
                    "souvent géré en amont par le bandeau cookies : à confirmer par un test (requêtes réseau avant et "
                    "après le choix dans le bandeau).",
        "sheet_server": "Server-side",
        "server_title": "Hits envoyés à un endpoint de tagging server-side (ce qui quitte le navigateur)",
        "server_headers": ["Plateforme", "Endpoint serveur", "ID Tag", "Événement / hit", "Paramètres envoyés",
                           "Données fournies par l'utilisateur", "Remarques"],
        "sheet_live": "Test réel",
        "live_title": "Test en conditions réelles : ce qui est parti du navigateur, étape par étape et par destination",
        "live_headers": ["Étape testée", "État du consentement"], "live_notes": "Remarques / verdict",
        "server_title_flows": "Flux du conteneur de tagging server-side : hits entrants, puis requêtes sortantes",
        "server_headers_flows": ["Plateforme", "Sens", "Endpoint serveur", "ID balise / client", "Événement / hit",
                                 "Destination", "Paramètres envoyés", "Données fournies par l'utilisateur",
                                 "Consentement", "Remarques"],
        "server_note_flows": "Entrants : les hits que reçoivent les clients (depuis le conteneur web). Sortants : ce que "
                             "chaque balise serveur envoie, de serveur à serveur sauf pixel renvoyé au navigateur. Lu dans "
                             "l'export, sauf si l'aperçu du serveur a été vu.",
        "server_note": "Ce que le serveur fait ensuite de ces hits (partenaires destinataires, règles de consentement, "
                       "enrichissement) n'est pas visible depuis le conteneur web : il faut l'export du conteneur "
                       "serveur ou son mode aperçu.",
        "active_prefix": "Actif", "inactive_prefix": "Inactif",
        "statuses": ["Actif", "Actif (planifié)", "Inactif (pausé)", "Inactif (expiré)", "Inactif (jamais lancé)"],
        "verdicts": ["à corriger", "à arbitrer", "à surveiller", "à confirmer", "à exclure", "OK"], "observed": "observé",
        "too_many": "Plus de %d tags : augmenter MAX_ROW dans le script.",
    },
}


def _put(ws, row, col, value):
    """Writes a value as data: a text starting with '=' stays a text, it never becomes a formula."""
    c = ws.cell(row=row, column=col, value=value)
    if isinstance(value, str) and value.startswith("="):
        c.data_type = "s"
    return c


def _findings(spec):
    return spec.get("findings") or spec.get("constats") or []


SKILL_DIR = Path(__file__).resolve().parent.parent


def skill_sections(skill_dir=SKILL_DIR):
    """{"<file> > <heading>": text of the section, subsections included} for SKILL.md and references/*.md."""
    skill_dir = Path(skill_dir)
    files = [skill_dir / "SKILL.md"] + sorted((skill_dir / "references").glob("*.md"))
    out = {}
    for path in files:
        if not path.exists():
            continue
        lines = path.read_text(encoding="utf-8").splitlines()
        heads, in_code = [], False
        for i, line in enumerate(lines):
            if line.lstrip().startswith("```"):
                in_code = not in_code
                continue
            m = None if in_code else re.match(r"^(#{1,6})\s+(.*?)\s*$", line)
            if m:
                heads.append((i, len(m.group(1)), m.group(2).strip()))
        rel = path.relative_to(skill_dir).as_posix()
        seen = [t for _, _, t in heads]
        for k, (i, level, text) in enumerate(heads):
            end = next((j for j, lv, _ in heads[k + 1:] if lv <= level), len(lines))
            name = text
            if seen.count(text) > 1:   # "Rarer forms" under several families: name the parent too
                parent = next((t for _, lv, t in reversed(heads[:k]) if lv < level), "")
                name = "%s > %s" % (parent, text)
            out.setdefault("%s > %s" % (rel, name), "\n".join(lines[i:end]))
    return out


def rule_fingerprint(text):
    """Short hash of a section, blind to line wrapping (a reflow is not a change of rule)."""
    return hashlib.sha1(" ".join(text.split()).encode("utf-8")).hexdigest()[:10]


def skill_version(skill_dir=SKILL_DIR):
    path = Path(skill_dir) / "VERSION"
    return path.read_text(encoding="utf-8").strip() if path.exists() else ""


def _basis_errors(spec, sections):
    errors = []
    for n, f in enumerate(_findings(spec), start=1):
        basis = f.get("basis")
        if basis is None:
            continue
        if not isinstance(basis, list) or not all(isinstance(b, dict) and b.get("rule") for b in basis):
            errors.append("findings #%d: 'basis' must be a list of {\"rule\": ..., \"script\": ...} with a rule" % n)
            continue
        for b in basis:
            if sections and b["rule"] not in sections:
                near = difflib.get_close_matches(b["rule"], list(sections), n=2, cutoff=0.5)
                errors.append("findings #%d: basis rule %r is not '<file> > <exact heading>' of this skill%s"
                              % (n, b["rule"], (" (closest: %s)" % " | ".join(near)) if near else ""))
    return errors


def finding_id(title, taken):
    """A new stable id for a finding: from its title when first stamped, never recomputed afterwards."""
    k = 0
    while True:
        fid = "f-" + hashlib.sha1(("%s|%d" % (" ".join(str(title).split()), k)).encode("utf-8")).hexdigest()[:6]
        if fid not in taken:
            return fid
        k += 1


def stamp_spec(spec, skill_dir=SKILL_DIR):
    """Adds the skill version, to each basis rule the fingerprint of its section, and an id to each finding that has
    none (existing ids are kept). Returns the number of rules stamped."""
    sections = skill_sections(skill_dir)
    spec["skill_version"] = skill_version(skill_dir)
    taken = {f.get("id") for f in _findings(spec) if f.get("id")}
    for f in _findings(spec):
        if not f.get("id"):
            f["id"] = finding_id(f.get("title", ""), taken)
            taken.add(f["id"])
    count = 0
    for f in _findings(spec):
        for b in f.get("basis") or []:
            if b.get("rule") in sections:
                b["fingerprint"] = rule_fingerprint(sections[b["rule"]])
                count += 1
    return count


def recheck_spec(spec, skill_dir=SKILL_DIR):
    """[(finding number, title, rule, state, id)] for each rule that changed, disappeared or was never stamped."""
    sections = skill_sections(skill_dir)
    out = []
    for n, f in enumerate(_findings(spec), start=1):
        for b in f.get("basis") or []:
            rule = b.get("rule")
            if rule not in sections:
                state = "missing"
            elif not b.get("fingerprint"):
                state = "not stamped"
            elif b["fingerprint"] != rule_fingerprint(sections[rule]):
                state = "changed"
            else:
                continue
            out.append((n, f.get("title", ""), rule, state, f.get("id") or ""))
    return out


def validate_spec(spec, L):
    """Raises ValueError listing everything that would make the workbook wrong or inconsistent."""
    errors = []
    categories = spec.get("categories") or []
    for n, t in enumerate(spec.get("tags", []), start=1):
        ref = "tag #%d (%s %s)" % (n, t.get("platform"), t.get("id"))
        if not t.get("platform") or t.get("id") in (None, ""):
            errors.append("%s: 'platform' and 'id' are required" % ref)
        if t.get("status") not in L["statuses"]:
            errors.append("%s: status %r is not in the vocabulary %s" % (ref, t.get("status"), L["statuses"]))
        if t.get("category") not in categories:
            errors.append("%s: category %r is missing from 'categories'" % (ref, t.get("category")))
    for n, row in enumerate(spec.get("consent_rows", []), start=1):
        if not isinstance(row, list) or len(row) != 6:
            errors.append("consent_rows #%d: 6 cells expected (platform, type, source, behaviour, "
                          "initialisation, update)" % n)
    for n, r in enumerate(spec.get("server_side", []), start=1):
        if not isinstance(r, dict) or not r.get("platform") or not r.get("endpoint"):
            errors.append("server_side #%d: 'platform' and 'endpoint' are required" % n)
    live = spec.get("live_test")
    if live:
        cols = live.get("columns") or []
        if not cols:
            errors.append("live_test: 'columns' is required")
        if live.get("column_groups") and sum(g.get("span", 0) for g in live["column_groups"]) != len(cols):
            errors.append("live_test: the spans of 'column_groups' must add up to the number of columns")
        for n, r in enumerate(live.get("rows") or [], start=1):
            if not r.get("step") or len(r.get("cells") or []) != len(cols):
                errors.append("live_test row #%d: 'step' and one cell per column (%d) are required" % (n, len(cols)))
    scale = spec.get("verdict_scale") or L["verdicts"]
    observed = spec.get("observed_label") or L["observed"]
    ranks = []
    for n, e in enumerate(spec.get("summary_findings") or [], start=1):
        if e.get("ref") and not (isinstance(e["ref"], int) and 1 <= e["ref"] <= len(_findings(spec))):
            errors.append("summary_findings #%d: 'ref' must be the number of a finding (1..%d)" % (n, len(_findings(spec))))
        if not e.get("finding") or not e.get("verdict"):
            errors.append("summary_findings #%d: 'finding' and 'verdict' are required" % n)
            continue
        # case aside (a cell may start with a capital, as in the example spec)
        base = re.sub(r"\s*\(%s\)$" % re.escape(observed), "", re.sub(r"\s*\*$", "", str(e["verdict"]).strip()),
                      flags=re.I).lower()
        if base not in [s.lower() for s in scale]:
            errors.append("summary_findings #%d: verdict %r is not on the scale %s (suffixes: '*', ' (%s)')"
                          % (n, e["verdict"], scale, observed))
        else:
            ranks.append(([s.lower() for s in scale].index(base), n))
    # SKILL.md step 7 ("Families combine"): a "to confirm" whose check would make it "to fix" comes before "to watch".
    # Such a row (a "to confirm" followed by a "to fix", "to decide" or "to watch" row) ranks just after the rows above it.
    eff = []
    for i, (r, n) in enumerate(ranks):
        if len(scale) >= 4 and r == 3 and any(r2 <= 2 for r2, _ in ranks[i + 1:]):
            r = max([0] + [r0 for r0, _ in ranks[:i] if r0 <= 1]) + 0.5
        eff.append(r)
    if eff != sorted(eff):
        errors.append("summary_findings: rows must follow the order of the scale %s (now: %s); only a \"%s\" that "
                      "would be \"%s\" once confirmed may come before \"%s\", after the \"%s\" rows"
                      % (scale, ", ".join(scale[r] for r, _ in ranks), scale[3] if len(scale) >= 4 else "",
                         scale[0], scale[2] if len(scale) >= 4 else "", scale[0]))
    for n, k in enumerate(spec.get("kpis", []), start=1):
        if not k.get("label"):
            errors.append("kpis #%d: 'label' is required" % n)
    seen_ids = {}
    for n, f in enumerate(_findings(spec), start=1):
        if not f.get("title") or not f.get("text"):
            errors.append("findings #%d: 'title' and 'text' are required" % n)
        fid = f.get("id")
        if fid is not None:
            if not isinstance(fid, str) or not fid.strip():
                errors.append("findings #%d: 'id' must be a non-empty text" % n)
            elif fid in seen_ids:
                errors.append("findings #%d: id %r is already the id of finding #%d (an id is unique; give a new finding "
                              "no id and let --stamp make one)" % (n, fid, seen_ids[fid]))
            else:
                seen_ids[fid] = n
    errors += _basis_errors(spec, skill_sections())
    if errors:
        raise ValueError("Invalid spec, nothing written:\n- " + "\n- ".join(errors))


def _expand(formula):
    for token, rng in RANGE.items():
        formula = formula.replace(token, rng)
    return formula


def _prefix_test(range_ref, prefix):
    """Language-independent test 'the status starts with <prefix>' (Active/Inactive)."""
    return 'LEFT(%s,%d)="%s"' % (range_ref, len(prefix), prefix)


def _ends_star(v):
    return isinstance(v, str) and v.rstrip().endswith("*")


def _asterisk_note(spec, L, summary=False):
    """Legend text if a value shown on that sheet ends with '*' (Summary: key figures and verdicts;
    Consent sheet: key figures or consent rows)."""
    used = any(_ends_star(k.get("value")) for k in spec.get("kpis", []))
    if summary:
        used = used or any(_ends_star(e.get(k)) for e in spec.get("summary_findings") or [] for k in ("verdict", "action"))
    else:
        used = used or any(_ends_star(c) for row in spec.get("consent_rows", []) for c in row)
    return spec.get("consent_asterisk_note", L["asterisk"]) if used else None


def _legend(ws, row, text, last_col):
    c = _put(ws, row, 1, text)
    c.font, c.alignment = Font(name=FONT_NAME, size=9, italic=True, color="7F6000"), WRAP_TOP
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=last_col)
    ws.row_dimensions[row].height = 30


def _section(ws, row, text):
    ws.cell(row=row, column=1, value=text).font = SECTION_FONT
    return row + 1


def _header(ws, row, labels):
    for col, label in enumerate(labels, start=1):
        c = ws.cell(row=row, column=col, value=label)
        c.font, c.fill, c.alignment = HEADER_FONT, HEADER_FILL, CENTER
    ws.row_dimensions[row].height = 30


def _build_summary(wb, spec, platforms, L):
    ws = wb.active
    ws.title = L["sheet_summary"]
    ws.sheet_view.showGridLines = False
    act = L["active_prefix"]
    ina = L["inactive_prefix"]
    unknown = [p for p in platforms if p in (spec.get("inactive_unknown") or [])]

    _put(ws, 1, 1, spec.get("title", L["default_title"])).font = TITLE_FONT
    for row, text in ((2, spec.get("subtitle", "")), (3, spec.get("method_note", L["default_method"]))):
        c = _put(ws, row, 1, text)
        c.font, c.alignment = SUBTITLE_FONT, WRAP_TOP
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=6)
        ws.row_dimensions[row].height = max(15, 14 * math.ceil(len(str(text)) / 150))

    r = 5
    scope = spec.get("scope_limits") or []
    if scope:
        r = _section(ws, r, L["scope_section"])
        r = _bullets(ws, r, scope)
        r += 1
    essentials = spec.get("summary_findings") or []
    if essentials:
        r = _section(ws, r, L["essentials_section"])
        # finding in A, verdict in B, action across C:E, detail in F (widths set at the end)
        h = L["essentials_headers"]
        _header(ws, r, [h[0], h[1], h[2], "", "", h[3]])
        ws.merge_cells(start_row=r, start_column=3, end_row=r, end_column=5)
        r += 1
        for e in essentials:
            detail = e.get("where") or ""
            ref = e.get("ref")
            if ref:
                title = _findings(spec)[ref - 1]["title"]
                detail = (L["finding_ref"] % title) + (" ; " + detail if detail else "")
            cells = {1: e.get("finding"), 2: e.get("verdict"), 3: e.get("action"), 4: "", 5: "", 6: detail}
            for col, v in cells.items():
                c = _put(ws, r, col, v)
                c.font, c.border, c.alignment = BODY_FONT, BORDER, WRAP_TOP
                if col == 2:
                    c.font = BOLD_BODY_FONT
                if e.get("highlight"):
                    c.fill = ANOMALY_FILL
            if ref:
                link = ws.cell(row=r, column=6)
                link.hyperlink = "#'%s'!A%d" % (L["sheet_findings"], _finding_row(ref, spec))
                link.font = Font(name=FONT_NAME, size=10, color="1F4E79", underline="single")
            ws.merge_cells(start_row=r, start_column=3, end_row=r, end_column=5)
            lines = max(len(str(cells[1] or "")) / 55, len(str(cells[3] or "")) / 50, len(str(cells[6] or "")) / 55)
            ws.row_dimensions[r].height = max(30, 14 * math.ceil(lines))
            r += 1
        r += 1
    sources = spec.get("sources", [])
    if sources:
        r = _section(ws, r, L["sources_section"])
        _header(ws, r, L["sources_headers"])
        r += 1
        for s in sources:
            vals = [s.get("platform"), s.get("container"), s.get("version"), s.get("source"), s.get("generated"), s.get("limits")]
            for col, v in enumerate(vals, start=1):
                c = _put(ws, r, col, v)
                c.font, c.border, c.alignment = BODY_FONT, BORDER, WRAP_TOP
            ws.row_dimensions[r].height = max(30, 14 * math.ceil(len(str(s.get("limits", ""))) / 55))
            r += 1
        r += 1

    r = _section(ws, r, L["kpi_section"])
    auto = [
        (L["kpi_total"], "=COUNTA(%s)" % RANGE["{ID}"]),
        (L["kpi_active"], "=SUMPRODUCT(--(%s))" % _prefix_test(RANGE["{STATUS}"], act)),
        (L["kpi_inactive"] + (L["kpi_inactive_partial"] % ", ".join(unknown) if unknown and len(unknown) < len(platforms) else ""),
         L["inactive_unknown"] if unknown and len(unknown) == len(platforms)
         else "=SUMPRODUCT(--(%s))" % _prefix_test(RANGE["{STATUS}"], ina)),
        (L["kpi_platforms"], len(platforms)),
    ]
    for label, val in auto:
        ws.cell(row=r, column=1, value=label).font = BODY_FONT
        c = ws.cell(row=r, column=2, value=val)
        c.font, c.alignment = BOLD_BODY_FONT, Alignment(horizontal="left")
        r += 1
    for kpi in spec.get("kpis", []):
        _put(ws, r, 1, kpi["label"]).font = BODY_FONT
        if kpi.get("formula"):
            c = ws.cell(row=r, column=2, value=_expand(kpi["formula"]))
        else:
            c = _put(ws, r, 2, kpi.get("value"))
        c.font, c.alignment = BOLD_BODY_FONT, Alignment(horizontal="left")
        r += 1
    note = _asterisk_note(spec, L, summary=True)
    if note:
        _legend(ws, r, note, 6)
        r += 1

    r += 1
    r = _section(ws, r, L["by_platform"])
    _header(ws, r, L["by_platform_headers"])
    r += 1
    first = r
    for p in platforms:
        _put(ws, r, 1, p)
        ws.cell(row=r, column=2, value="=COUNTIF(%s,A%d)" % (RANGE["{PLATFORM}"], r))
        ws.cell(row=r, column=3, value="=SUMPRODUCT((%s=A%d)*(%s))" % (RANGE["{PLATFORM}"], r, _prefix_test(RANGE["{STATUS}"], act)))
        if p in unknown:
            ws.cell(row=r, column=4, value=L["inactive_unknown"])
        else:
            ws.cell(row=r, column=4, value="=SUMPRODUCT((%s=A%d)*(%s))" % (RANGE["{PLATFORM}"], r, _prefix_test(RANGE["{STATUS}"], ina)))
        for col in range(1, 5):
            c = ws.cell(row=r, column=col)
            c.font, c.border = BODY_FONT, BORDER
            if col > 1:
                c.alignment = CENTER
        r += 1
    ws.cell(row=r, column=1, value=L["total"]).font = BOLD_BODY_FONT
    for col, letter in ((2, "B"), (3, "C"), (4, "D")):
        val = "=SUM(%s%d:%s%d)" % (letter, first, letter, r - 1) if r > first else 0
        if col == 4 and unknown and len(unknown) == len(platforms):
            val = L["inactive_unknown"]          # no platform shows its inactive tags: a 0 would read as "none"
        c = ws.cell(row=r, column=col, value=val)
        c.font, c.alignment = BOLD_BODY_FONT, CENTER
    if unknown:
        r += 1
        _legend(ws, r, L["inactive_unknown_note"] % ", ".join(unknown), 6)

    r += 2
    r = _section(ws, r, L["by_category"])
    _header(ws, r, L["by_category_headers"])
    r += 1
    first = r
    active_cats = {t.get("category") for t in spec.get("tags", []) if str(t.get("status", "")).startswith(act)}
    for cat in [c for c in spec.get("categories", []) if c in active_cats]:
        _put(ws, r, 1, cat)
        ws.cell(row=r, column=2, value="=SUMPRODUCT((%s=A%d)*(%s))" % (RANGE["{CATEGORY}"], r, _prefix_test(RANGE["{STATUS}"], act)))
        for col in (1, 2):
            c = ws.cell(row=r, column=col)
            c.font, c.border = BODY_FONT, BORDER
            if col == 2:
                c.alignment = CENTER
        r += 1
    ws.cell(row=r, column=1, value=L["total"]).font = BOLD_BODY_FONT
    # no active tag: no row above, and SUM(Bn:Bn-1) would reference its own cell (#VALUE! after recalculation)
    tot = ws.cell(row=r, column=2, value="=SUM(B%d:B%d)" % (first, r - 1) if r > first else 0)
    tot.font, tot.alignment = BOLD_BODY_FONT, CENTER

    for col, w in {"A": 58, "B": 26, "C": 16, "D": 22, "E": 16, "F": 60}.items():
        ws.column_dimensions[col].width = w
    return ws


def _build_tags(wb, spec, L):
    ws = wb.create_sheet(TAGS_SHEET)
    ws.sheet_view.showGridLines = False
    tags = spec.get("tags", [])
    extra = [k for k in EXTRA_KEYS if any(str(t.get(k) or "").strip() for t in tags)]
    labels = list(L["tags_headers"]) + [L["tags_extra_headers"][EXTRA_KEYS.index(k)] for k in extra]
    for col, label in enumerate(labels, start=1):
        c = ws.cell(row=1, column=col, value=label)
        c.font, c.fill, c.alignment = HEADER_FONT, HEADER_FILL, CENTER
    ws.row_dimensions[1].height = 32

    if len(tags) + 1 > MAX_ROW:
        raise ValueError(L["too_many"] % (MAX_ROW - 1))
    act = L["active_prefix"].lower()
    for i, t in enumerate(tags, start=2):
        for col, key in enumerate(COLUMN_KEYS + extra, start=1):
            cell = _put(ws, i, col, t.get(key, ""))
            cell.font, cell.border = BODY_FONT, BORDER
            cell.alignment = Alignment(horizontal="center", vertical="top") if key in ("platform", "id") else WRAP_TOP
        status = ws.cell(row=i, column=10)
        status.fill = ACTIVE_FILL if str(status.value).strip().lower().startswith(act) else INACTIVE_FILL
        if "ANOMAL" in str(ws.cell(row=i, column=11).value or "").upper():  # ANOMALY / ANOMALIE
            ws.cell(row=i, column=11).fill = ANOMALY_FILL

    last_row = 1 + len(tags)
    widths = {"A": 14, "B": 9, "C": 34, "D": 24, "E": 20, "F": 44, "G": 38, "H": 34, "I": 34, "J": 16, "K": 46}
    widths.update({"LM"[n]: (22 if k == "vendor_id" else 40) for n, k in enumerate(extra)})
    for col, w in widths.items():
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "C2"
    if last_row >= 2:
        tab = Table(displayName="TagsInventory", ref="A1:%s%d" % ("KLM"[len(extra)], last_row))
        tab.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
        ws.add_table(tab)
    return ws


def _build_consent(wb, spec, L):
    ws = wb.create_sheet(L["sheet_consent"])
    ws.sheet_view.showGridLines = False
    ws["A1"] = L["consent_title"]
    ws["A1"].font = SECTION_FONT
    _header(ws, 2, L["consent_headers"])

    r = 3
    for row_data in spec.get("consent_rows", []):
        for col, val in enumerate(row_data, start=1):
            c = _put(ws, r, col, val)
            c.font, c.border, c.alignment = BODY_FONT, BORDER, WRAP_TOP
        ws.row_dimensions[r].height = max(30, 14 * math.ceil(max(len(str(v)) for v in row_data) / 34))
        r += 1

    note = _asterisk_note(spec, L)
    if note:
        _legend(ws, r, note, 6)
        r += 1

    extra = spec.get("consent_extra_notes", [])
    if extra:
        r += 1
        ws.cell(row=r, column=1, value=L["consent_extra"]).font = BOLD_BODY_FONT
        r += 1
        for p in extra:
            c = ws.cell(row=r, column=1, value="•  " + p)
            c.font, c.alignment = BODY_FONT, WRAP_TOP
            ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=6)
            ws.row_dimensions[r].height = max(30, 14 * math.ceil(len(p) / 120))
            r += 1

    for col, w in {"A": 16, "B": 26, "C": 32, "D": 40, "E": 30, "F": 30}.items():
        ws.column_dimensions[col].width = w
    return ws


def _bullets(ws, r, items, last_col=6, width=150):
    """One merged, wrapped row per item; returns the next free row."""
    for text in items:
        c = _put(ws, r, 1, "•  " + text)
        c.font, c.alignment = BODY_FONT, WRAP_TOP
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=last_col)
        ws.row_dimensions[r].height = max(15, 14 * math.ceil(len(text) / width))
        r += 1
    return r


def _finding_row(n, spec=None):
    """Row of finding n's title in the Findings sheet: after the scope block if any (section title,
    one row per item, blank), then the findings title, a blank row, and 3 rows per finding."""
    k = len((spec or {}).get("scope_limits") or [])
    return 3 + (k + 2 if k else 0) + 3 * (n - 1)


def _build_findings(wb, spec, L):
    ws = wb.create_sheet(L["sheet_findings"])
    ws.sheet_view.showGridLines = False
    r = 1
    scope = spec.get("scope_limits") or []
    if scope:
        ws.cell(row=1, column=1, value=L["scope_section"]).font = SECTION_FONT
        r = _bullets(ws, 2, scope, width=130) + 1
    ws.cell(row=r, column=1, value=L["findings_title_live" if spec.get("live_test") else "findings_title"]).font = SECTION_FONT
    for n, item in enumerate(_findings(spec), start=1):
        r = _finding_row(n, spec)
        _put(ws, r, 1, item["title"]).font = BOLD_BODY_FONT
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=6)
        cell = _put(ws, r + 1, 1, item["text"])
        cell.font, cell.alignment = BODY_FONT, WRAP_TOP
        if item.get("highlight"):
            for col in range(1, 7):
                ws.cell(row=r + 1, column=col).fill = ANOMALY_FILL
        ws.merge_cells(start_row=r + 1, start_column=1, end_row=r + 1, end_column=6)
        ws.row_dimensions[r + 1].height = max(32, 14 * math.ceil(len(item["text"]) / 130))
    for col, w in {"A": 16, "B": 26, "C": 32, "D": 40, "E": 30, "F": 30}.items():
        ws.column_dimensions[col].width = w
    return ws


def _build_server(wb, spec, L):
    ws = wb.create_sheet(L["sheet_server"])
    ws.sheet_view.showGridLines = False
    # a server container's flows: direction, destination and consent get their own columns
    flows = any(item.get(k) for item in spec["server_side"] for k in ("direction", "destination", "consent"))
    keys = (("platform", "direction", "endpoint", "tag_id", "event", "destination", "parameters", "user_data",
             "consent", "notes") if flows else ("platform", "endpoint", "tag_id", "event", "parameters", "user_data", "notes"))
    _put(ws, 1, 1, L["server_title_flows" if flows else "server_title"]).font = SECTION_FONT
    _header(ws, 2, L["server_headers_flows" if flows else "server_headers"])
    r = 3
    for item in spec["server_side"]:
        vals = [item.get(k, "") for k in keys]
        for col, v in enumerate(vals, start=1):
            c = _put(ws, r, col, v)
            c.font, c.border, c.alignment = BODY_FONT, BORDER, WRAP_TOP
        ws.row_dimensions[r].height = max(30, 14 * math.ceil(max(len(str(v)) for v in vals) / 40))
        r += 1
    _legend(ws, r + 1, L["server_note_flows" if flows else "server_note"], len(keys))
    widths = ({"A": 14, "B": 11, "C": 30, "D": 10, "E": 26, "F": 28, "G": 40, "H": 30, "I": 32, "J": 40} if flows else
              {"A": 14, "B": 34, "C": 9, "D": 34, "E": 48, "F": 36, "G": 44})
    for col, w in widths.items():
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "A3"
    return ws


def _build_live(wb, spec, L):
    live = spec["live_test"]
    ws = wb.create_sheet(L["sheet_live"])
    ws.sheet_view.showGridLines = False
    _put(ws, 1, 1, L["live_title"]).font = SECTION_FONT
    r = 2
    if live.get("context"):
        c = _put(ws, 2, 1, live["context"])
        c.font, c.alignment = SUBTITLE_FONT, WRAP_TOP
        ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=len(live["columns"]) + 3)
        ws.row_dimensions[2].height = max(30, 14 * math.ceil(len(live["context"]) / 160))
        r = 3
    headers = L["live_headers"] + list(live["columns"]) + [L["live_notes"]]
    groups = live.get("column_groups") or []
    if groups:
        col = 3
        for g in groups:
            c = _put(ws, r, col, g["label"])
            c.font, c.fill, c.alignment, c.border = HEADER_FONT, PatternFill(start_color="2F5597", end_color="2F5597", fill_type="solid"), CENTER, BORDER
            if g["span"] > 1:
                ws.merge_cells(start_row=r, start_column=col, end_row=r, end_column=col + g["span"] - 1)
            col += g["span"]
        ws.row_dimensions[r].height = 30
        r += 1
    _header(ws, r, headers)
    first = r + 1
    r += 1
    for item in live.get("rows") or []:
        vals = [item.get("step", ""), item.get("consent", "")] + list(item["cells"]) + [item.get("notes", "")]
        for col, v in enumerate(vals, start=1):
            c = _put(ws, r, col, v)
            c.font, c.border, c.alignment = BODY_FONT, BORDER, WRAP_TOP
            if 3 <= col < len(vals) and v and not str(v).startswith(("-", "—", "non ", "not ")):
                c.fill = ACTIVE_FILL
        ws.row_dimensions[r].height = max(30, 14 * math.ceil(max(len(str(v)) for v in vals) / 22))
        r += 1
    if live.get("legend"):
        _legend(ws, r + 1, live["legend"], len(headers))
    widths = [30, 20] + [17] * len(live["columns"]) + [48]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = ws.cell(row=first, column=3)
    return ws


def build_workbook(spec: dict, output_path: str) -> str:
    """Builds the audit workbook (Summary, Findings, Tags, Consent, plus "server_side" and "live_test" when given).

    Then run /mnt/skills/public/xlsx/scripts/recalc.py on the produced file.
    """
    lang = spec.get("lang", "en")
    if lang not in LABELS:
        raise ValueError("lang must be one of %s" % sorted(LABELS))
    L = LABELS[lang]
    validate_spec(spec, L)
    platforms = list(spec.get("platforms") or [])
    for t in spec.get("tags", []):
        if t.get("platform") and t["platform"] not in platforms:
            platforms.append(t["platform"])
    wb = openpyxl.Workbook()
    _build_summary(wb, spec, platforms, L)
    if _findings(spec):
        _build_findings(wb, spec, L)
    _build_tags(wb, spec, L)
    _build_consent(wb, spec, L)
    if spec.get("server_side"):
        _build_server(wb, spec, L)
    if spec.get("live_test"):
        _build_live(wb, spec, L)
    wb.save(output_path)
    return output_path


CSV_KEYS = ["container", "version", "source"] + COLUMN_KEYS + EXTRA_KEYS


def write_tags_csv(spec, path):
    """The Tags table as a normalised CSV: the same columns, with English keys, in every audit and every language,
    so that tags can be compared across audits. Each row carries its container, version and source, taken from the
    first row of `sources` with the same platform. UTF-8 with a BOM, so that spreadsheet tools read the accents."""
    import csv
    by_platform = {}
    for s in spec.get("sources") or []:
        by_platform.setdefault(s.get("platform"), s)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(CSV_KEYS)
        for t in spec.get("tags") or []:
            src = by_platform.get(t.get("platform"), {})
            row = {"container": src.get("container", ""), "version": src.get("version", ""), "source": src.get("source", "")}
            row.update({k: t.get(k, "") for k in COLUMN_KEYS + EXTRA_KEYS})
            w.writerow([str(row[k] if row[k] is not None else "").replace("\r\n", "\n") for k in CSV_KEYS])
    return len(spec.get("tags") or [])


def json_layout(text):
    """How a JSON file was written, so that rewriting it keeps its layout: indent (None for one line, a number of
    spaces, or a tab), non-ASCII characters kept or escaped, final newline."""
    m = re.search(r"\n([ \t]+)\S", text)
    indent = None if m is None else ("\t" if m.group(1).startswith("\t") else len(m.group(1)))
    ascii_only = bool(re.search(r"\\u[0-9a-fA-F]{4}", text)) and all(ord(c) < 128 for c in text)
    return {"indent": indent, "ensure_ascii": ascii_only, "newline": text.endswith("\n")}


def dump_like(spec, layout):
    text = json.dumps(spec, ensure_ascii=layout["ensure_ascii"], indent=layout["indent"])
    return text + ("\n" if layout["newline"] else "")


def _recheck_cli(paths):
    total = 0
    for p in paths:
        with open(p, "r", encoding="utf-8") as f:
            spec = json.load(f)
        rows = recheck_spec(spec)
        total += len(rows)
        print("%s (skill %s): %s" % (p, spec.get("skill_version") or "version not stamped",
                                     "%d rule(s) to recheck" % len(rows) if rows else "every rule unchanged"))
        for n, title, rule, state, fid in rows:
            print("  finding %d%s, %s: %s [%s]" % (n, " (%s)" % fid if fid else "", title, rule, state))
    return total


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["--recheck"]:
        if len(args) < 2:
            sys.exit("Usage: python build_audit_xlsx.py --recheck spec.json [spec.json ...]")
        _recheck_cli(args[1:])
        sys.exit(0)
    stamp = "--stamp" in args
    args = [a for a in args if a != "--stamp"]
    csv_path = None
    if "--csv" in args:
        i = args.index("--csv")
        csv_path = args[i + 1] if i + 1 < len(args) else None
        args = args[:i] + args[i + 2:]
    if len(args) != 2 or ("--csv" in sys.argv and not csv_path):
        print("Usage: python build_audit_xlsx.py spec.json output.xlsx [--csv tags.csv] [--stamp]\n"
              "       python build_audit_xlsx.py --recheck spec.json [spec.json ...]")
        sys.exit(1)
    with open(args[0], "r", encoding="utf-8") as f:
        _text = f.read()
    _spec = json.loads(_text)
    try:
        build_workbook(_spec, args[1])
    except ValueError as e:
        sys.exit(str(e))
    print("OK -> %s  (now run recalc.py on this file)" % args[1])
    if stamp:
        n = stamp_spec(_spec)
        with open(args[0], "w", encoding="utf-8") as f:   # same layout as the file read: only the stamp changes
            f.write(dump_like(_spec, json_layout(_text)))
        print("Stamped %s: skill %s, %d rule(s) fingerprinted" % (args[0], _spec["skill_version"] or "(no VERSION file)", n))
    if csv_path:
        print("CSV -> %s  (%d tags, normalised columns)" % (csv_path, write_tags_csv(_spec, csv_path)))
