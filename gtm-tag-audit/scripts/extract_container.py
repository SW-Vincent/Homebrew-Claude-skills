#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Detects the format of a tag management container and turns it into a readable,
tag-by-tag view (triggers, blockers and scopes resolved).

Recognised formats (platform, source):
  GTM            client code (gtm.js)             "var data = {"resource": ...}"
  GTM            interface export / API           {"exportFormatVersion":..., "containerVersion": {...}}
  MTM            client code (container_XXX.js)   "window.MatomoTagManager.addContainer({...})"
  MTM            interface export / API           {"idcontainer":..., "tags":[... "fire_trigger_ids"]}
  Tag Commander  client code (tc_*.js)            header comment "tagContainer Generator"
  (Tag Commander interface export: format not documented, no sample available)

Usage:
  python extract_container.py FILE [--out view.json] [--raw raw.json] [--table] [--all]

  --out    write the resolved view (meta, tags, triggers, source limits)
  --raw    also write the raw extracted object (GTM/MTM) or the TC indexes
           (use it to read a custom HTML or a JS variable in full)
  --table  print one compact line per tag (for direct reading)
  --all    include GTM infrastructure tags (__tg, __hl, __lcl, __cl...); excluded
           by default because they do not exist in interface exports

Always run this on the file on disk (an attachment), never on text pasted in chat:
these files are 250-500 KB and would flood the context window.
"""
import argparse
import datetime
import hashlib
import os
import json
import re
import sys
from urllib.parse import urlparse

GTM_INFRA = {"__tg", "__hl", "__lcl", "__cl", "__fsl", "__sdl", "__tl", "__evl", "__ytl",
             "__ecl", "__rep"}  # click listener per trigger; remote config loader of a destination (client code only)
HOST_RE = re.compile(r"(?:https?:)?//([a-z0-9][a-z0-9.\-]*\.[a-z]{2,})(?=[/:?\"'\\)\s]|$)", re.I)


# ------------------------------------------------------------------- utilities
def read_text(path):
    with open(path, "rb") as f:
        raw = f.read()
    for enc in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue


def balanced_json(text, start):
    """End index (exclusive) of the {...} object starting at text[start], ignoring strings."""
    depth, in_str, esc = 0, False, False
    for i in range(start, len(text)):
        c = text[i]
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
        else:
            if c == '"':
                in_str = True
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    return i + 1
    raise ValueError("unbalanced braces (file truncated?)")


def js_block_end(text, start):
    """Index of the '}' closing the block whose opening '{' is just before text[start].
    Skips '...' and "..." strings. Returns -1 if the block never closes."""
    depth, quote, esc = 1, None, False
    for i in range(start, len(text)):
        c = text[i]
        if quote:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == quote:
                quote = None
        elif c in "\"'":
            quote = c
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i
    return -1


def fix_mojibake(s):
    """Repairs UTF-8 text that was read twice as latin-1 (e.g. 'tÃ©lÃ©phone')."""
    if isinstance(s, str) and ("Ã" in s or "Â" in s):
        for enc in ("cp1252", "latin-1"):  # cp1252 first: 'É' read twice gives 'Ã‰', which latin-1 cannot encode
            try:
                return s.encode(enc).decode("utf-8")
            except (UnicodeEncodeError, UnicodeDecodeError):
                continue
    return s

# client-code tag parameters kept whole in the view
WHOLE_PARAMS = {"vtp_html", "vtp_eventSettingsTable", "vtp_configSettingsTable", "vtp_eventParameters", "vtp_fieldsToSet"}


def short(s, n=140):
    s = re.sub(r"\s+", " ", str(s)).strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def hosts_in(text, limit=8):
    seen = []
    for m in HOST_RE.finditer(text or ""):
        h = m.group(1).lower()
        if h not in seen:
            seen.append(h)
    return seen[:limit]


# ---------------------------------------------------------------------- signals
# Three cross-cutting questions, answered from the text of each tag (never from the tool's own
# runtime library, which contains every keyword): does it send hits to a server-side tagging
# endpoint, does it send user-provided data (enhanced conversions, advanced matching), and does
# it drive a vendor consent API other than a plain block. Each entry: (label, regex); a %s in the
# label receives the first captured group.
Q = r"""\\?['"]"""  # a quote, possibly escaped
SIGNAL_PATTERNS = {
    "server_side": [
        ("server_container_url = %s", r"server_container_url" + Q + r"?\s*[:,=]\s*" + Q + r"?([^'\"\\,}\s]+)"),
        ("transport_url = %s", r"transport_url" + Q + r"?\s*[:,=]\s*" + Q + r"?([^'\"\\,}\s]+)"),
        ("first_party_collection flag", r"first_party_collection"),
        ("Commanders Act event API cact('trigger', '%s') (server-side platform, to confirm)",
         r"cact\(\s*" + Q + r"trigger" + Q + r"\s*,\s*" + Q + r"([\w.-]+)"),
        ("Meta eventID present: deduplication with a server-side event (Conversions API) is probable",
         r"fbq\([^)]{0,300}\beventID\b"),
        ("Meta Conversions API parameter builder loaded (prepares fbc/fbp for server events): Conversions API "
         "probable, to confirm", r"meta-capi-param-builder|clientParamBuilder"),
    ],
    "user_data": [
        ("gtag user_data set in code", r"gtag\(\s*" + Q + r"set" + Q + r"\s*,\s*" + Q + r"user_data"),
        ("user_data parameter in code", r"[{,]\s*" + Q + r"?user_data" + Q + r"?\s*:"),
        ("enhanced_conversion_data variable", r"enhanced_conversion_data"),
        ("allow_enhanced_conversions flag", r"allow_enhanced_conversions"),
        ("Meta advanced matching: fbq init with user fields (%s)",
         r"fbq\(\s*" + Q + r"init" + Q + r"\s*,[^)]{0,80}[{,]\s*" + Q + r"?(em|ph|fn|ln|external_id)" + Q + r"?\s*:"),
        ("TikTok ttq.identify (user data)", r"ttq\.identify\("),
        ("Microsoft UET enhanced conversions: uetq set pid", r"uetq\.push\(\s*" + Q + r"set" + Q + r"\s*,\s*\{\s*" + Q + r"?pid"),
    ],
    "consent_api": [
        ("Google Consent Mode: gtag consent %s", r"gtag\(\s*" + Q + r"consent" + Q + r"\s*,\s*" + Q + r"(default|update)"),
        ("Google Consent Mode default values: %s", r"gtag\(\s*" + Q + r"consent" + Q + r"\s*,\s*" + Q + r"default" + Q
         + r"\s*,\s*\{([^}]{1,400})\}"),
        ("Microsoft UET consent mode: uetq consent %s",
         r"uetq\.push\(\s*" + Q + r"consent" + Q + r"\s*,\s*" + Q + r"(default|update)"),
        ("Meta consent API: fbq consent %s", r"fbq\(\s*" + Q + r"consent" + Q + r"\s*,\s*" + Q + r"(revoke|grant)"),
        ("Meta Limited Data Use: dataProcessingOptions", r"dataProcessingOptions"),
        ("Piano Analytics consent mode: pa.consent.setMode(%s)", r"pa\.consent\.setMode\(\s*" + Q + r"([\w-]+)"),
        ("Piano Analytics privacy mode (older API): pa.privacy.setMode(%s)", r"pa\.privacy\.setMode\(\s*" + Q + r"([\w-]+)"),
        ("Piano consent by purpose: %s", r"((?:pa|tp)\.consent\.setByPurpose)"),
        ("TikTok consent API: ttq.%sConsent", r"ttq\.(hold|grant|revoke)Consent"),
        ("Pinterest consent API: pintrk setconsent", r"pintrk\(\s*" + Q + r"setconsent"),
        ("Microsoft Clarity consent API", r"clarity\(\s*" + Q + r"consent"),
        ("tarteaucitron service loaded by the CMP itself: %s",  # every service of push('a', 'b', ...), not the first only
         r"tarteaucitron\.job\b[^;]{0,60}?\.push\(\s*(" + Q + r"\w+" + Q + r"(?:\s*,\s*" + Q + r"\w+" + Q + r")*)"),
        ("Matomo consent API: %s",
         Q + r"(requireConsent|requireCookieConsent|setConsentGiven|setCookieConsentGiven|rememberConsentGiven|"
             r"rememberCookieConsentGiven|forgetConsentGiven|forgetCookieConsentGiven)" + Q),
    ],
}
SIGNAL_RE = {cat: [(label, re.compile(rx)) for label, rx in items] for cat, items in SIGNAL_PATTERNS.items()}
# ldu / dpo (Meta limited data use, data processing options) as a key or a key part only: a case-insensitive
# search found "ldU" inside "thresholdUnits" (scroll listener setting)
CONSENT_KEY_RE = re.compile(r"(?i:consent|_storage$|wait_for_update|url_?passthrough|ads_?data_?redaction)"
                            r"|(?:(?<![A-Za-z])(?:ldu|dpo)|(?<![A-Z])(?:Ldu|Dpo|LDU|DPO))(?![a-z])")
MATCHING_KEY_RE = re.compile(r"advanced.?matching|edvanced.?matching|enhanced.?conversion", re.I)


# A value that looks like a regular expression (".*", "^...", "...$", "\\d", "(a|b)") under an operator that
# compares plain text: GTM compares it literally, so the condition (almost) never matches. Typical case: the
# "Use regex matching" box left unchecked on a custom event trigger whose event name is ".*".
# alternation: inside a group, between groups "(a)|(b)", or bare "a|b" (no spaces: a title separator " | " is text)
REGEX_LIKE_RE = re.compile(r"\.\*|\.\+|^\^|[^\\]\$$|\\[dwsb.]|\([^)]*\|[^)]*\)|\)\|\(|[\w)\]]\|[\w(\[]")
PLAIN_OPS = {"_eq", "_cn", "_sw", "_ew", "EQUALS", "CONTAINS", "STARTS_WITH", "ENDS_WITH"}


def regex_under_plain_operator(op, value):
    return op in PLAIN_OPS and isinstance(value, str) and bool(REGEX_LIKE_RE.search(value))


def leaves(obj):
    """Every string found in a nested structure, one per line: the text signals are searched in."""
    out = []

    def walk(v):
        if isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, (list, tuple)):
            for x in v:
                walk(x)
        elif isinstance(v, str):
            out.append(v)
    walk(obj)
    return "\n".join(out)


def scan_signals(text):
    """{category: [labels]} for the patterns found in a tag's own text."""
    found = {}
    for cat, items in SIGNAL_RE.items():
        for label, rx in items:
            for m in rx.finditer(text or ""):
                g = m.group(1) if rx.groups else ""
                if label.startswith("tarteaucitron service"):  # a list of quoted names: the names, comma-separated
                    g = ", ".join(re.findall(r"\w+", re.sub(Q, " ", g)))
                value = label % g if "%s" in label else label
                if value not in found.setdefault(cat, []):
                    found[cat].append(value)
    return found


def add_signal(row, cat, label):
    sig = row.setdefault("signals", {})
    if label not in sig.setdefault(cat, []):
        sig[cat].append(label)


def merge_signals(row, found):
    for cat, labels in found.items():
        for label in labels:
            add_signal(row, cat, label)


# Settings whose off value is the default and says nothing about consent: listing them as consent signals is noise.
SILENT_WHEN_OFF = re.compile(r"(?i)^((enable)?url_?pass_?through|dpoLDU)$")  # LDU: a US privacy option


def _meta_template_consent(scalars):
    """The Meta pixel template of the gallery (field pixelId) calls fbq('consent', ...) before init: 'revoke' only when
    its consent field is exactly false, 'grant' otherwise (empty included), which leaves only the trigger to hold
    the pixel back. Translated instead of listed raw."""
    if "pixelId" not in scalars or "consent" not in scalars:
        return None
    if str(scalars["consent"]).lower() == "false":
        return ("Meta pixel template: consent=False calls fbq('consent','revoke') before init: the pixel sends nothing "
                "until a tag of the template with consent true fires")
    return ("Meta pixel template: consent=%s calls fbq('consent','grant') before init: Meta's consent mode holds nothing "
            "back, only the tag's trigger does" % scalars["consent"])


def setting_signals(row, scalars):
    """Signals read from a tag's own settings (name -> scalar value), whatever the template."""
    meta = _meta_template_consent(scalars)
    if meta:
        add_signal(row, "consent_api", meta)
    consent = ["%s=%s" % (k, scalars[k]) for k in sorted(scalars) if CONSENT_KEY_RE.search(k)
               and not (meta and k == "consent")
               and not (SILENT_WHEN_OFF.search(k) and str(scalars[k]).lower() in ("false", "0", ""))]
    if consent:
        add_signal(row, "consent_api", "consent-related settings of the tag: " + short(", ".join(consent), 260))
    for k in sorted(scalars):
        if MATCHING_KEY_RE.search(k) and str(scalars[k]).lower() == "true":
            add_signal(row, "user_data", "setting %s = true" % k)
        if re.search(r"param_?builder", k, re.I) and str(scalars[k]).lower() == "true":
            add_signal(row, "server_side", "setting %s = true: Meta Conversions API parameter builder (prepares fbc/fbp "
                       "for server events); a hint of a Conversions API setup, not a proof (on by default in some "
                       "templates)" % k)


def variable_consent_settings(variables):
    """Variables that carry consent settings themselves (a gallery template's configuration variable: Piano
    requireConsent and consentDefaultMode, a CMP's settings), which no tag signal shows. Matomo configurations have
    their own summary line."""
    out = []
    for v in variables:
        params = v.get("params") or {}
        if not isinstance(params, dict) or "matomo" in str(v.get("type") or "").lower():
            continue
        keys = ["%s=%s" % (k, params[k]) for k in sorted(params)
                if CONSENT_KEY_RE.search(k) and not isinstance(params[k], (dict, list))]
        if keys:
            out.append("%s#%s (%s)" % (v.get("name") or "(unnamed)", v.get("id"), short(", ".join(keys), 160)))
    return out


def google_routing(rows, server_map):
    """Second pass on Google tags: which GA4 events inherit the server endpoint of their Google tag.
    rows: [(row, kind, measurement_id, endpoint or None, pairs, extras)]"""
    by_id = {}
    for row, kind, mid, endpoint, pairs, extras in rows:
        if kind == "googtag" and endpoint:
            by_id.setdefault(mid, (endpoint, row["id"]))
            entry = server_map.setdefault(endpoint, {"endpoint": endpoint, "declared_by": [], "measurement_ids": [],
                                                     "hits": []})
            entry["declared_by"].append(row["id"])
            if mid not in entry["measurement_ids"]:
                entry["measurement_ids"].append(mid)
            add_signal(row, "server_side", "Google tag sends its hits to the server endpoint %s" % endpoint)
            entry["hits"].append({"tag_id": row["id"], "event": "(Google tag: page_view and automatic events unless "
                                  "disabled)", "parameters": dict(pairs), **extras})
    for row, kind, mid, endpoint, pairs, extras in rows:
        if kind == "gaawe" and mid in by_id:
            endpoint, parent = by_id[mid]
            add_signal(row, "server_side", "GA4 event routed to the server endpoint %s (inherits from Google tag %s)"
                       % (endpoint, parent))
            server_map[endpoint]["hits"].append({"tag_id": row["id"], "event": extras.pop("event", None),
                                                 "parameters": dict(pairs), **extras})


# -------------------------------------------------------------------- detection
def detect(text):
    stripped = text.lstrip()
    if stripped[:1] in "{[":
        try:
            d = json.loads(text)
        except ValueError:
            d = None
        if isinstance(d, dict):
            if "containerVersion" in d or ("tag" in d and "trigger" in d):
                return ("GTM", "interface export"), d
            tags = d.get("tags")
            if "idcontainer" in d or (isinstance(tags, list) and any("fire_trigger_ids" in t for t in tags)):
                return ("MTM", "interface export"), d
    if "MatomoTagManager.addContainer(" in text:
        return ("MTM", "client code"), None
    if re.search(r'var data = \s*\{\s*"resource"', text):
        return ("GTM", "client code"), None
    if "tagContainer Generator" in text[:600] or re.search(r"tC\.container_\d+_\d+", text):
        return ("Tag Commander", "client code"), None
    return None, None


# -------------------------------------------------------------------------- GTM
GTM_OPS = {"_eq": "=", "_cn": "contains", "_sw": "starts with", "_ew": "ends with", "_re": "matches regex",
           "_lt": "<", "_le": "<=", "_gt": ">", "_ge": ">=", "_css": "CSS selector", "_um": "URL matches"}


def _gtm_pairs(v):
    """['list', ['map', 'key', K, 'value', V], ...] -> [(K, V), ...]"""
    out = []
    if isinstance(v, list) and v and v[0] == "list":
        for row in v[1:]:
            if isinstance(row, list) and row and row[0] == "map":
                d = dict(zip(row[1::2], row[2::2]))
                out.append((d.get("key"), d.get("value")))
    return out


def _url_component(m):
    """URL / referrer variable: the component, and for a query component the key(s) it reads. Without the key,
    a condition such as {{url.QUERY}} equals 401 reads as the whole query string."""
    comp = m.get("vtp_component", "URL")
    if comp == "QUERY" and m.get("vtp_queryKey"):
        comp += ":" + str(m.get("vtp_queryKey"))
        if str(m.get("vtp_enableMultiQueryKeys")).lower() == "true":
            comp += " (several keys)"
        if str(m.get("vtp_enableIgnoreEmptyQueryParam")).lower() == "true":
            comp += " (empty values ignored)"
    return comp


def _gtm_macro_desc(m, macros=None, depth=0):
    f = m.get("function", "")
    sub = macros if depth < 3 else None  # nested variables, bounded to avoid cycles

    def r(v):
        return _gtm_render(v, sub, depth + 1)

    if f in ("__smm", "__remm"):
        kind = "lookup" if f == "__smm" else "regex-table"
        pairs = ", ".join("%s=>%s" % (r(k), r(v)) for k, v in _gtm_pairs(m.get("vtp_map")))
        default = " ; default=%s" % r(m.get("vtp_defaultValue")) if "vtp_defaultValue" in m else ""
        return short("%s(%s : %s%s)" % (kind, r(m.get("vtp_input")), pairs, default), 220)
    if f == "__j":
        return "JS variable:%s" % m.get("vtp_name")
    if f == "__d":
        attr = m.get("vtp_attributeName")
        return "DOM:%s%s" % (m.get("vtp_elementId") or m.get("vtp_elementSelector"),
                             " (attribute %s)" % attr if attr else " (text)")
    if f == "__gas":
        return "GA settings (Universal Analytics):%s" % r(m.get("vtp_trackingId"))
    if f == "__awec":
        fields = ", ".join("%s=%s" % (k[4:], r(v)) for k, v in sorted(m.items())
                           if k.startswith("vtp_") and k not in ("vtp_mode", "vtp_isAutoCollectPiiEnabledFlag"))
        return short("user-provided data (mode=%s%s%s)" % (
            m.get("vtp_mode"), ": " if fields else "", fields), 220)
    if f == "__v":
        return "dataLayer:%s" % m.get("vtp_name")
    if f in ("__u", "__f"):
        return ("url." if f == "__u" else "referrer.") + _url_component(m)
    if f == "__e":
        return "event"
    if f == "__c":
        return "constant:%s" % m.get("vtp_value")
    if f == "__k":
        return "cookie:%s" % m.get("vtp_name")
    if f == "__jsm":
        return "JS:" + short(r(m.get("vtp_javascript")), 70)
    if f == "__aev":
        return "auto-event:%s" % m.get("vtp_varType")
    if f.startswith("__cvt_"):
        # the settings tell two variables of the same template apart (e.g. two configurations, two site IDs)
        params = ", ".join("%s=%s" % (k[4:], r(v)) for k, v in sorted(m.items()) if k.startswith("vtp_"))
        return short("template-variable %s(%s)" % (f[2:], params), 160)
    return f


def _gtm_render(v, macros, depth=0):
    if isinstance(v, list) and v:
        if v[0] == "macro" and len(v) > 1:
            if macros is not None and isinstance(v[1], int) and v[1] < len(macros):
                desc = _gtm_macro_desc(macros[v[1]], macros, depth)
                fn = macros[v[1]].get("function") or ""
                if fn == "__jsm" or fn.startswith("__cvt_"):  # shortened: full code / settings in the view (variables, m<index>)
                    desc += " [m%d]" % v[1]
                return "{{%s}}" % desc
            return "{{m%s}}" % v[1]
        if v[0] == "template":
            return "".join(_gtm_render(x, macros, depth) for x in v[1:])
        if v[0] == "escape":
            return _gtm_render(v[1], macros, depth)
        return "[" + ",".join(_gtm_render(x, macros, depth) for x in v) + "]"
    return str(v)


def _gtm_tag_refs(v, tags):
    """['list', ['tag', index, option], ...] -> tag_ids of the tags fired before / after."""
    out = []
    if isinstance(v, list):
        for x in v[1:] if v and v[0] == "list" else [v]:
            if isinstance(x, list) and len(x) > 1 and x[0] == "tag" and isinstance(x[1], int) and x[1] < len(tags):
                out.append(str(tags[x[1]].get("tag_id")))
    return out


def _gtm_param_pairs(v, macros, depth=0, seen=None):
    """Every (parameter, value) row of the settings tables found in a value, following the variables
    it references (a 'Google tag: configuration / event settings' variable holds such a table)."""
    out = []
    seen = set() if seen is None else seen
    if isinstance(v, dict):
        for x in v.values():
            out += _gtm_param_pairs(x, macros, depth, seen)
    elif isinstance(v, list) and v:
        if v[0] == "map":
            d = dict(zip(v[1::2], v[2::2]))
            name = d.get("parameter", d.get("name"))
            if isinstance(name, str) and ("parameterValue" in d or "value" in d):
                out.append((name, short(_gtm_render(d.get("parameterValue", d.get("value")), macros), 160)))
                return out
        if v[0] == "macro" and len(v) > 1 and isinstance(v[1], int) and v[1] < len(macros) and depth < 3:
            if v[1] not in seen:
                seen.add(v[1])
                out += _gtm_param_pairs(macros[v[1]], macros, depth + 1, seen)
            return out
        for x in v[1:]:
            out += _gtm_param_pairs(x, macros, depth, seen)
    return out


# Personal data sent as plain event parameters or user properties (an e-mail read in a form field and sent as a
# GA4 user property): not a user-provided data variable, so no enhanced conversions, and in clear unless a
# variable hashes it. Matched on the parameter's name or the variable's name, and only when a variable fills it.
PERSONAL = re.compile(r"e-?mail|courriel|\bmail\b|phone|t[ée]l[ée]phone|\btel\b", re.I)
HASHED = re.compile(r"sha-?256|hash|hach", re.I)
EXPORT_VAR_KINDS = {"d": "DOM element", "v": "dataLayer", "jsm": "custom JavaScript", "j": "JavaScript variable",
                    "u": "URL", "k": "cookie", "f": "referrer", "awec": "user-provided data"}


def personal_data_signals(row, groups, google):
    """groups: [(kind, [(name, value, source)])]; adds one user_data signal per personal field found."""
    for kind, pairs in groups:
        for name, value, source in pairs:
            text = "%s %s" % (name, value)
            if name == "user_data" or "{{" not in str(value) or source == "user-provided data" \
                    or not PERSONAL.search(text):
                continue
            how = ("hashed by the variable, check the format" if HASHED.search(str(value)) else
                   "in clear (read in the page)" if re.search(r"DOM|^\{\{(Form|Element)", str(value)) or source == "DOM element"
                   else "in clear unless the page provides it hashed")
            add_signal(row, "user_data", "sends '%s' as a %s = %s%s, %s; not a user-provided data variable (no "
                       "enhanced conversions from it)%s" % (
                           name, kind, value, " (%s)" % source if source else "", how,
                           "; personal data in GA4 is against Google's terms" if google else ""))


def _gtm_macro_closure(v, macros, acc, depth=0):
    """Indexes of the variables a value references, directly or through other variables."""
    if isinstance(v, dict):
        for x in v.values():
            _gtm_macro_closure(x, macros, acc, depth)
    elif isinstance(v, list) and v:
        if v[0] == "macro" and len(v) > 1 and isinstance(v[1], int) and v[1] < len(macros):
            if v[1] not in acc and depth < 4:
                acc.add(v[1])
                _gtm_macro_closure(macros[v[1]], macros, acc, depth + 1)
            return
        for x in v:
            _gtm_macro_closure(x, macros, acc, depth)


def _google_extras(get, pairs, user_data_desc):
    """Common description of what a Google tag carries besides its event parameters."""
    extras = {}
    if str(get("sendEcommerceData")).lower() == "true":
        extras["ecommerce"] = "ecommerce data sent (source: %s)" % (get("getEcommerceDataFrom") or "dataLayer")
    if "user_data" in dict(pairs):
        extras["user_data"] = user_data_desc or dict(pairs)["user_data"]
    return extras


# Google tag settings of the container (GTM "Google tag" settings since the move to destination tags):
# gtagConfig entries in the export, __ogt_* / __ccd_* entries in the client code's tag list (they are settings,
# not tags: the export has no tag for them). __ccd_* come from the destination's own settings (Google Ads side)
# and are only in the client code. Meanings marked "to confirm" were not checked against the GTM interface.
SETTING_LABELS = {
    "ogt_consent_defaults": "Consent Mode default",
    "ogt_dtc": "data transmission controls",
    "ogt_auto_events": "events collected automatically",
    "ogt_1p_data_v2": "user-provided data",
    "ogt_cross_domain": "cross-domain (domain linking)",
    "ogt_ads_datatos": "Google Ads customer data terms",
    "ccd_ads_conv_marking": "conversions defined in Google Ads from events or URLs",
    "ccd_em_page_view": "page view settings",
    "ccd_em_form": "form events settings",
    "ccd_add_1p_data": "user-provided data accepted on hits",
}
CCD_STEPS = {"ccd_ads_first", "ccd_ads_last", "ccd_enable_cm", "ccd_ga_first", "ccd_ga_last"}
DTC_LABELS = {"preventAnalytics": "behavioral analytics data blocked until consent",
              "restrictAdvertisingTransmission": "advertising data restricted when consent is denied",
              "preventAllConsent": "\"manage default consent settings for data collection\" (per a container owner)"}
# Operators of the matching rules (booleanExpressionValue.type), read in the evaluator of the client code.
RULE_OPS = {1: "OR", 2: "AND", 3: "NOT", 4: "matches regex", 5: "equals", 6: "starts with", 7: "ends with",
            8: "contains", 9: "<", 10: "<=", 11: ">", 12: ">=", 13: "in list"}


def render_rule(e):
    """Matching rule of a __ccd_* setting (JSON) as text, e.g. (a matches regex 'x' AND b equals 'y')."""
    if isinstance(e, str):
        try:
            e = json.loads(e)
        except ValueError:
            return e
    if "booleanExpressionValue" in e:
        e = e["booleanExpressionValue"]
    if "contextValue" in e:
        return ".".join(e["contextValue"].get("keyParts", []))
    for k in ("stringValue", "integerValue", "doubleValue", "booleanValue"):
        if k in e:
            return "'%s'" % e[k] if k == "stringValue" else str(e[k])
    op, args = RULE_OPS.get(e.get("type"), "op%s" % e.get("type")), e.get("args", [])
    if op in ("OR", "AND"):
        return "(" + (" %s " % op).join(render_rule(a) for a in args) + ")"
    if op == "NOT":
        return "NOT " + render_rule(args[0])
    parts = [render_rule(a) for a in args]
    if op == "equals" and parts and parts[0].startswith("'"):  # value first: put the field first
        parts = parts[::-1]
    return "%s %s %s" % (parts[0], op, " ".join(parts[1:]))


def _truthy(v):
    return str(v).lower() == "true"


def describe_setting(kind, p):
    """One plain-language line for a Google tag setting (kind without its __ prefix, p = its parameters)."""
    if kind == "ogt_consent_defaults":
        parts = []
        for key, what in (("adsToggle", "advertising"), ("analyticsToggle", "analytics")):
            mode = p.get(key.replace("Toggle", "TargetingMode"))
            region = "all regions" if mode == "ALL" else "regions: %s" % mode if mode else "regions not stated"
            parts.append("%s denied by default (%s)" % (what, region) if _truthy(p.get(key))
                         else "no denied default for %s" % what)
        return "; ".join(parts)
    if kind == "ogt_dtc":
        on = [DTC_LABELS.get(k, k) + (" (%s)" % p["level"] if k == "restrictAdvertisingTransmission" and p.get("level")
                                      else "") for k, v in p.items() if k != "level" and _truthy(v)]
        return ("on: " + "; ".join(on)) if on else "nothing restricted (%s all off)" % ", ".join(sorted(p))
    if kind == "ogt_auto_events":
        ev = {k[6:]: _truthy(v) for k, v in p.items() if k.startswith("enable") and not k.endswith("Hidden")}
        on, off = sorted(k for k, v in ev.items() if v), sorted(k for k, v in ev.items() if not v)
        return "on: %s | off: %s" % (", ".join(on) or "none", ", ".join(off) or "none")
    if kind == "ogt_1p_data_v2":
        return "collection %s; automatic detection %s; manual selectors %s" % tuple(
            "on" if _truthy(p.get(k)) else "off" for k in ("isEnabled", "isAutoEnabled", "isManualEnabled"))
    if kind == "ogt_cross_domain":
        return ("linker on domains: %s (forms decorated, incoming links accepted, parameter in the query); "
                "this is not URL passthrough" % ", ".join(p.get("rules")) if p.get("rules") else "no domain")
    if kind == "ogt_ads_datatos":
        return "accepted: sets ads_customer_data_terms for the destination"
    if kind == "ccd_ads_conv_marking":
        return "; ".join("label %s when %s" % (r.get("conversionLabel"), render_rule(r.get("matchingRules", "{}")))
                         for r in p.get("conversionRules") or []) or "no rule"
    if kind == "ccd_add_1p_data":
        return "sources accepted: %s; on hits where %s" % (
            ", ".join(k[6:] for k, v in sorted(p.items()) if k.startswith("accept") and _truthy(v)) or "none",
            render_rule(p["matchingRules"]) if p.get("matchingRules") else "not stated")
    return ", ".join("%s=%s" % (k, v) for k, v in sorted(p.items()) if k != "instanceDestinationId") or "no setting"


def _and_conditions(e):
    """Leaf conditions of a matching rule joined by AND only (None if the rule has an OR or a NOT)."""
    e = e.get("booleanExpressionValue", e)
    op = RULE_OPS.get(e.get("type"))
    if op == "AND":
        out = []
        for a in e.get("args", []):
            sub = _and_conditions(a)
            if sub is None:
                return None
            out += sub
        return out
    if op in ("OR", "NOT"):
        return None
    return [e]


PAGE_LOAD_RE = re.compile(r"gtm\.(js|dom|load|init|init_consent)\b|All Pages|Toutes les pages|Initiali[sz]ation|Page View|"
                          r"Consent Initiali[sz]ation|DOM Ready|Window Loaded|2147479553|2147479573|2147479572", re.I)


def _ga_id(v):
    m = re.search(r"\b(G-[A-Z0-9]{4,})\b", str(v or ""))
    return m.group(1) if m else None


def template_permissions(p):
    """A client-code template's permissions as the view shows them: the URLs it may inject, the globals it may read,
    write or call (dataLayer, a vendor's queue), and the others in short."""
    out = {"inject_script": (p.get("inject_script") or {}).get("urls")}
    keys = (p.get("access_globals") or {}).get("keys") or []
    if keys:
        out["access_globals"] = ["%s (%s)" % (k.get("key"), "".join(c for c, f in (("r", "read"), ("w", "write"),
                                                                                    ("x", "execute")) if k.get(f)) or "-")
                                 for k in keys if isinstance(k, dict)]
    for name, val in p.items():
        if name not in ("inject_script", "access_globals"):
            out[name] = short(json.dumps(val, ensure_ascii=False), 200)
    return out


def _settings_table(v):
    """A GA4 settings table (configSettingsTable, eventSettingsTable...) as {parameter: value}, from the client code
    form '[list,[map,parameter,x,parameterValue,y],...]' or the export form (a JSON list of MAPs)."""
    out = {}
    if isinstance(v, str) and v.lstrip().startswith("[{"):
        try:
            v = json.loads(v)
        except ValueError:
            pass
    if isinstance(v, list):
        for m in v:
            kv = {x.get("key"): x.get("value") for x in (m.get("map") or []) if isinstance(x, dict)} if isinstance(m, dict) else {}
            if kv.get("parameter"):
                out[str(kv["parameter"])] = str(kv.get("parameterValue"))
        return out
    txt = str(v or "")  # values can hold brackets ({{JS:...[m11]}}) and the table can be cut: split on the rows
    for chunk in re.split(r"\],\s*\[map,", txt):
        m = re.search(r"parameter,([^,\]]+),parameterValue,(.*)", chunk, re.S)
        if m:
            out[m.group(1)] = re.sub(r"\]+$", "", m.group(2))
    return out


PURCHASE_EVENT_RE = re.compile(r"\b(?:purchase|checkout_completed|order_completed|transaction|commande_validee|achat)\b", re.I)
BEGIN_CHECKOUT_RE = re.compile(r"\b(?:begin_checkout|checkout_started|initiate_?checkout)\b", re.I)


def identical_tag_checks(rows):
    """GTM tags with the same type, settings and firing and blocking rules (the tag ID aside): each event sent as many
    times (SKILL.md family 6, "identical tags fired by the same trigger")."""
    seen = {}
    for r in rows:
        if r.get("infrastructure") or not str(r.get("status") or "active").startswith("active"):
            continue
        k = json.dumps([r.get("type"), r.get("params"), r.get("firing"), r.get("blocking")], sort_keys=True,
                       ensure_ascii=False)
        seen.setdefault(k, []).append(str(r.get("id")))
    return ["identical tags (same type, settings, firing and blocking triggers): %s, each event sent %d times"
            % (", ".join(ids), len(ids)) for ids in seen.values() if len(ids) > 1]


def endpoint_protocol_checks(rows):
    """A server_container_url or transport_url written without https://: the hits may not reach the server (the
    library can read it as a path of the page's own host); the live check settles it (host of the /g/collect requests)."""
    out = []
    for r in rows:
        p = r.get("params") or {}
        vals = [(k, p.get(k)) for k in ("server_container_url", "transportUrl", "transport_url")]
        tbl = {}
        for key in ("configSettingsTable", "eventSettingsTable", "fieldsToSet"):
            tbl.update(_settings_table(p.get(key)))
        vals += [(k, tbl.get(k)) for k in ("server_container_url", "transport_url")]
        for k, v in vals:
            v = str(v or "").strip()
            if v and "{{" not in v and not re.match(r"(?i)https?://|//", v):
                out.append("%s written without https:// in tag %s (%s): where the hits go is to verify (host of the "
                           "/g/collect requests in a live check)" % (k, r.get("id"), v))
    return sorted(set(out))


def google_tag_checks(rows):
    """What the GA4 and Google Ads tags prove from their own settings (families 3 and 6): a page view sent twice, debug
    mode left on, a purchase or a valued conversion that cannot be deduplicated, several Consent Mode defaults."""
    out = []
    active = [r for r in rows if str(r.get("status") or "active").startswith("active") and not r.get("infrastructure")]
    def typ(r):
        return str(r.get("type") or "").lstrip("_")
    def fires(r):
        return json.dumps(r.get("firing"), ensure_ascii=False)
    def loads(r):
        return bool(PAGE_LOAD_RE.search(fires(r)))
    def table(r):
        p = r.get("params") or {}
        t = {}
        for k in ("configSettingsTable", "eventSettingsTable", "eventParameters", "fieldsToSet"):
            t.update(_settings_table(p.get(k)))
        return t
    gtags = [r for r in active if typ(r) == "googtag" and _ga_id((r.get("params") or {}).get("tagId"))
             and str(table(r).get("send_page_view", "")).lower() != "false"]
    for ev in [r for r in active if typ(r) == "gaawe" and str((r.get("params") or {}).get("eventName")) == "page_view"]:
        mid = _ga_id((ev.get("params") or {}).get("measurementIdOverride") or (ev.get("params") or {}).get("measurementId"))
        for g in gtags:
            if mid and mid == _ga_id(g["params"].get("tagId")) and (fires(g) == fires(ev) or (loads(g) and loads(ev))):
                out.append("page view sent twice to %s: Google tag %s already sends one (send_page_view not set to false) "
                           "and GA4 event tag %s sends page_view on the same page load" % (mid, g["id"], ev["id"]))
    for r in active:
        if typ(r) in ("googtag", "gaawe") and str(table(r).get("debug_mode", "")).lower() in ("true", "1"):
            out.append("debug_mode left on in tag %s: all its hits are marked as debug traffic (DebugView), which the "
                       "'Developer traffic' data filter can remove from reports" % r["id"])
        p = r.get("params") or {}
        if typ(r) == "gaawe" and str(p.get("eventName")) == "purchase" and str(p.get("sendEcommerceData")).lower() != "true" \
                and not p.get("eventSettingsVariable") and "transaction_id" not in table(r):
            out.append("GA4 purchase in tag %s without transaction_id: repeated purchases (a reloaded confirmation page) "
                       "are not deduplicated" % r["id"])
        if typ(r) == "gaawe" and "value" in table(r) and "currency" not in table(r) \
                and str(p.get("sendEcommerceData")).lower() != "true" and not p.get("eventSettingsVariable"):
            out.append("GA4 event %s sends a value without currency: Google needs the currency to count the value" % r["id"])
        # a purchase conversion: the value names a purchase, or the firing event is a purchase one (the value may come
        # from a neutral key such as ecommerce.value); a conversion that fires on the start of the checkout is left out
        # (Shopify's data.checkout serves the start of the checkout as well as the purchase)
        if typ(r) == "awct" and p.get("conversionValue") not in (None, "", "0") and not p.get("orderId") \
                and (re.search(r"purchase|order|transaction|revenue|checkout|commande|achat", str(p.get("conversionValue")), re.I)
                     or PURCHASE_EVENT_RE.search(fires(r))) and not BEGIN_CHECKOUT_RE.search(fires(r)):
            out.append("Google Ads conversion %s reads a purchase value but has no order ID: repeated conversions "
                       "are not deduplicated" % r["id"])
    def template_default(r):
        # a CMP template from the gallery sets its defaults from a settings table (defaultSettings and the like)
        # whose rows name the consent types: no gtag call in its parameters for the signal to see
        if not typ(r).startswith("cvt"):
            return False
        return any(re.search(r"default", str(k), re.I) and re.search(r"ad_storage|analytics_storage|ad_user_data",
                                                                       json.dumps(v, ensure_ascii=False))
                   for k, v in (r.get("params") or {}).items())
    defaults = [r["id"] for r in active if any("consent default" in x for x in
                                                ((r.get("signals") or {}).get("consent_api") or []))
                or template_default(r)]
    if len(defaults) > 1:
        out.append("several Consent Mode defaults in the container (tags %s): the consent state is shared by the page, "
                   "so which one applies depends on their order and regions; check the first hits' gcs" % ", ".join(defaults))
    return out


EXPORT_EVENTS = {"CONSENT_INIT": "gtm.init_consent", "INIT": "gtm.init", "PAGEVIEW": "gtm.js", "DOM_READY": "gtm.dom",
                 "WINDOW_LOADED": "gtm.load", "CLICK": "gtm.click", "LINK_CLICK": "gtm.linkClick",
                 "FORM_SUBMISSION": "gtm.formSubmit", "HISTORY_CHANGE": "gtm.historyChange", "TIMER": "gtm.timer",
                 "SCROLL_DEPTH": "gtm.scrollDepth", "ELEMENT_VISIBILITY": "gtm.elementVisibility",
                 "YOU_TUBE_VIDEO": "gtm.video", "JS_ERROR": "gtm.pageError"}
ANY_RE = r"\s*(\^?\.\*\$?|\^?\.\+\$?|\.)\s*"


def _norm_rule(r):
    """A firing or blocking rule as (event, other conditions, has exceptions). event: the GTM event name, 'ANY' when
    the rule matches every event (regex .*), '?' when the event condition is not a plain equality (left alone)."""
    if "conditions" in r:  # export: the trigger type gives the event, a custom event its _event filter
        conds, event = [], EXPORT_EVENTS.get(r.get("type"), r.get("type"))
        for c in r.get("conditions") or []:
            m = re.match(r"\{\{_event\}\} (EQUALS|MATCH_REGEX|\w+) (.*)$", c)
            if m and r.get("type") == "CUSTOM_EVENT":
                event = m.group(2) if m.group(1) == "EQUALS" else ("ANY" if m.group(1) == "MATCH_REGEX"
                                                                   and re.fullmatch(ANY_RE, m.group(2)) else "?")
            else:
                conds.append(c)
        if r.get("type") == "CUSTOM_EVENT" and event == "CUSTOM_EVENT":
            event = "?"
        return event, frozenset(conds), False
    conds, event = [], None
    for c in r.get("if") or []:
        m = re.match(r"\{\{event\}\} (=|matches regex|[^ ]+) (.*)$", c)
        if m:
            event = m.group(2) if m.group(1) == "=" else ("ANY" if m.group(1) == "matches regex"
                                                          and re.fullmatch(ANY_RE, m.group(2)) else "?")
        else:
            conds.append(c)
    return event or "?", frozenset(conds), bool(r.get("unless"))


def blocker_checks(rows):
    """Blockers that cancel their tag or never apply (family 6), from the conditions alone. A blocker covers a
    trigger when it matches the same event (or every event) and each of its conditions is one of the trigger's:
    whenever the trigger fires, the blocker fires too. A blocker whose event is never the event of any trigger of
    the tag blocks nothing: GTM only applies an exception that fires on the same event."""
    out = []
    for r in rows:
        if r.get("infrastructure") or not str(r.get("status") or "active").startswith("active"):
            continue
        fires = [_norm_rule(x) for x in r.get("firing") or []]
        blocks = [(x, _norm_rule(x)) for x in r.get("blocking") or []]
        if not fires or not blocks:
            continue
        covered = all(any(not bu and be != "?" and (be == "ANY" or be == fe) and bc <= fc for _, (be, bc, bu) in blocks)
                      for fe, fc, fu in fires)
        if covered:
            out.append("tag %s never fires: each of its triggers is covered by a blocker that fires on the same event "
                       "with the same conditions (or fewer)" % r["id"])
            continue
        never = sorted({be for _, (be, _, _) in blocks if be not in ("ANY", "?")
                        and not re.search(r"[*+?|()\[\]^$]", be)  # a regex under '=': the regex check reports it
                        and all(fe not in ("ANY", "?") and fe != be for fe, _, _ in fires)})
        if never:
            n = sum(1 for _, (be, _, _) in blocks if be in never)
            out.append("%s of tag %s can never apply: %s on %s, never the event of the tag's triggers (%s), and GTM only "
                       "applies an exception on the same event" % (
                           "%d blockers" % n if n > 1 else "blocker", r["id"], "they fire" if n > 1 else "it fires",
                           ", ".join(never), ", ".join(sorted({fe for fe, _, _ in fires}))))
    return out


PLACEHOLDER_RE = re.compile(r"\b(?:YOUR_[A-Z0-9_]+|INSERT_[A-Z0-9_]+|[A-Z_]*_ID_HERE|REPLACE_ME|XXX_[A-Z_]+)\b"
                            r"|\bG-X+\b|\bAW-[A-Z]*X[A-Z]*\b|['\"](?:TAG_ID|PIXEL_ID|MEASUREMENT_ID)['\"]")


def placeholder_checks(rows):
    """IDs that cannot be real: a template placeholder (YOUR_TAG_ID...), a GA4 ID of X letters of the wrong length
    (a real one has 10 characters after G-), Google Ads letters (Google Ads IDs are digits). With a server endpoint in
    the container a placeholder measurement ID is normal (the server container maps it to the real ID): a note."""
    server = any((t.get("signals") or {}).get("server_side") for t in rows)
    found = {}
    for t in rows:
        if t.get("infrastructure") or not str(t.get("status") or "active").startswith("active"):
            continue
        for m in PLACEHOLDER_RE.finditer(json.dumps(t.get("params"), ensure_ascii=False)):
            v = m.group(0).strip("'\"")
            if v.startswith("G-") and len(v) == 12:  # right length: Google's own documentation form, can't tell
                continue
            found.setdefault(v, []).append(t["id"])
    checks, notes = [], []
    for v, ids in sorted(found.items()):
        ids = sorted(set(ids), key=lambda x: (len(x), x))
        if server and re.match(r"G-", v):
            notes.append("placeholder measurement ID %s in tags %s: normal when the server container maps it to the real "
                         "ID (a server endpoint is declared here); check it in the server container" % (v, ", ".join(ids)))
        else:
            checks.append("placeholder ID %s in tags %s: no vendor account answers to it, the hits are lost"
                          % (v, ", ".join(ids)))
    return checks, notes


CONSENT_TOKENS = [  # consent identifiers that name one vendor (CMP service names), most specific first
    ("Meta", r"facebook\w*|fbpixel|meta_?pixel|\bmeta\b"), ("Google Ads", r"google_?ads|adwords|googleadwords|gads"),
    ("GA4", r"\bgtag\b|google_?analytics|\bga4\b|analytics_google"), ("TikTok", r"tiktok"), ("Xandr", r"xandr|appnexus"),
    ("Pinterest", r"pinterest"), ("LinkedIn", r"linkedin"), ("Microsoft Ads", r"bing|microsoft_?ads|\buet\b"),
    ("Criteo", r"criteo"), ("Snapchat", r"snap(chat)?"), ("Hotjar", r"hotjar"), ("Clarity", r"clarity")]
TAG_VENDORS = [("Meta", r"fbq\(|connect\.facebook\.net|facebook\.com/tr"), ("TikTok", r"ttq\.|analytics\.tiktok\.com"),
               ("Xandr", r"adnxs\.com"), ("Pinterest", r"pintrk|ct\.pinterest\.com"),
               ("LinkedIn", r"_linkedin_|snap\.licdn\.com|px\.ads\.linkedin"), ("Microsoft Ads", r"bat\.bing\.com|uetq"),
               ("Criteo", r"criteo"), ("Snapchat", r"snaptr|sc-static\.net"), ("Hotjar", r"hotjar"),
               ("Clarity", r"clarity\.ms")]


def _tag_vendor(t):
    typ = str(t.get("type") or "").lstrip("_")
    if typ in ("awct", "sp", "gclidw", "awcc", "awud"):
        return "Google Ads"
    if typ in ("gaawe",) or (typ == "googtag" and _ga_id((t.get("params") or {}).get("tagId"))):
        return "GA4"
    text = json.dumps(t.get("params"), ensure_ascii=False) + " ".join(t.get("hosts") or [])
    hits = {v for v, pat in TAG_VENDORS if re.search(pat, text, re.I)}
    return hits.pop() if len(hits) == 1 else None


def consent_vendor_checks(rows):
    """A tag whose consent condition names another vendor's CMP service (family 1, consent identifiers): seen as
    Google Ads and TikTok conversions waiting for the Meta service, GA4 for the Google Ads service."""
    out = []
    for t in rows:
        if t.get("infrastructure") or not str(t.get("status") or "active").startswith("active"):
            continue
        vendor = _tag_vendor(t)
        if not vendor:
            continue
        named = set()
        for r in t.get("firing") or []:
            for c in (r.get("if") or []) + (r.get("conditions") or []):
                if re.search(r"\b(does not|not |NOT_)", c):
                    continue
                value = c.split("}}", 1)[-1]
                for v, pat in CONSENT_TOKENS:
                    if re.search(pat, value, re.I):
                        named.add(v)
                        break
        if named and vendor not in named:
            out.append("tag %s (%s) waits for the consent of another vendor's CMP service (%s): it follows the visitor's "
                       "choice for that vendor, not for its own" % (t["id"], vendor, ", ".join(sorted(named))))
    return out



CONSENT_WORD = re.compile(r"consent|\bcmp|didomi|axeptio|tarteaucitron|optanon|onetrust|cookiebot|usercentrics|sirdata|"
                          r"euconsent|\btcf|granted|ad_storage|analytics_storage", re.I)


def _reads_consent(cond):
    """A condition that reads a consent state (not the event's name: a group member on the CMP's consent event waits
    for the choice, which is the right way)."""
    var, _, value = cond.strip().partition("}}")
    if not value or re.search(r"\{\{_?event$", var.strip(), re.I):
        return False
    return bool(CONSENT_WORD.search(var) or CONSENT_WORD.search(value))


def _member_reads_consent(conds):
    """A group member that reads a consent state: a consent condition, or any condition besides its event when that
    event is the CMP's own (tarteaucitronReady, cmp_ready...): it is then read once, when the CMP fires it."""
    events = [c for c in conds if re.search(r"\{\{_?event\}\}", c, re.I)]
    others = [c for c in conds if c not in events and c.strip()]
    if any(_reads_consent(c) for c in others):
        return True
    return bool(others) and any(CONSENT_WORD.search(e.split("}}", 1)[-1]) or
                                re.search(r"ready|loaded", e.split("}}", 1)[-1], re.I) for e in events)


def trigger_group_consent_checks(rows, triggers=None):
    """A tag fired by a trigger group whose member reads consent (family 1): a group fires once per page, when the
    last of its members occurs, so consent is read once, at that moment; a choice made later on the page is never
    acted on, even for a conversion. triggers: id -> trigger row (export), to read the members' conditions."""
    out = []
    for t in rows:
        if t.get("infrastructure") or not str(t.get("status") or "active").startswith("active"):
            continue
        groups = []
        for r in t.get("firing") or []:
            for c in r.get("if") or []:  # client code: the group is resolved in the condition's text
                m = re.search(r"trigger group (\S+): all of (.*?)(, fires once|$)", c)
                members = [re.split(r" & ", x.split(" UNLESS ")[0].strip(" ()")) for x in m.group(2).split(") + (")] if m else []
                if any(_member_reads_consent(mb) for mb in members):
                    groups.append(m.group(1))
            if r.get("type") == "TRIGGER_GROUP" and triggers:
                members = [(triggers.get(str(x)) or {}).get("conditions") or [] for x in r.get("group_of") or []]
                if any(_member_reads_consent(mb) for mb in members):
                    groups.append(str(r.get("name") or r.get("id")))
        if groups:
            out.append("tag %s fires through trigger group %s, whose member reads consent: a group fires once per page, "
                       "and the member's consent condition is read once, at that member's event: a choice made later "
                       "on the page is never acted on, even for a conversion" % (t["id"], ", ".join(groups)))
    return out

TEST_HOST_RE = re.compile(r"(?<![a-z0-9])(preprod|pre-prod|pprod|staging|recette|test|dev|uat|qualif|integ|sandbox)"
                          r"(?![a-z])", re.I)


def test_host_checks(rows):
    """Firing conditions on a test host (preprod, staging, recette...): the tag sends test traffic with the same IDs
    as production unless the IDs differ there (to watch)."""
    hosts = {}
    for t in rows:
        if t.get("infrastructure") or not str(t.get("status") or "active").startswith("active"):
            continue
        for r in t.get("firing") or []:
            for c in (r.get("if") or []) + (r.get("conditions") or []):
                var, _, value = c.partition("}}")
                if re.search(r"host|url|Page URL|Hostname", var, re.I) and not re.search(r"\b(does not|not |NOT_)", c):
                    for h in re.findall(r"[a-z0-9.-]+\.[a-z]{2,}", value.replace("\\", ""), re.I):  # regex escapes
                        if TEST_HOST_RE.search(h.split(".")[0] + "." + ".".join(h.split(".")[1:-1])) or \
                                TEST_HOST_RE.search(h):
                            hosts.setdefault(h.lower(), set()).add(t["id"])
    if not hosts:
        return []
    return ["firing conditions name test hosts (%s): tags %s fire there, with the production IDs unless the site sets "
            "others; check that test traffic is kept out of the reports" % (
                ", ".join(sorted(hosts)), ", ".join(sorted({i for v in hosts.values() for i in v}, key=lambda x: (len(x), x))))]


def conversion_rule_checks(settings):
    """Conversions defined in Google Ads whose URL conditions cannot hold together. Google Ads adds a domain
    condition (^https?://<domain>) fixed when the conversion event is created; if the page the user entered is
    on another host, or the domain has a character a browser never sends (accented host: sent in punycode),
    the conversion never fires."""
    out = []
    for st in settings:
        if st["type"] != "ccd_ads_conv_marking":
            continue
        for r in st["params"].get("conversionRules") or []:
            try:
                conds = _and_conditions(json.loads(r.get("matchingRules", "{}")))
            except ValueError:
                continue
            if not conds:
                continue
            hosts, pages = [], []
            for c in conds:
                args = c.get("args", [])
                field = next((".".join(a["contextValue"].get("keyParts", [])) for a in args if "contextValue" in a), "")
                val = next((a["stringValue"] for a in args if "stringValue" in a), None)
                if field != "hitData.page_location" or val is None:
                    continue
                op = RULE_OPS.get(c.get("type"))
                m = re.match(r"\^https\?://(.+)$", val) if op == "matches regex" else None
                if m:
                    hosts.append(m.group(1).replace("\\.", ".").rstrip("/"))
                elif op in ("contains", "starts with", "equals"):
                    h = re.sub(r"^https?://", "", val).split("/")[0]
                    if "." in h:
                        pages.append(h)
            why = []
            for h in hosts:
                if any(ord(ch) > 127 for ch in h):
                    why.append("domain %s has a non-ASCII character, a browser sends such a host in punycode" % h)
                for pg in pages:
                    if not (pg == h or pg.endswith("." + h)):
                        why.append("domain %s and page %s are on different hosts" % (h, pg))
            if why:
                out.append("conversion defined in Google Ads that can never fire (label %s): %s. The conversion's "
                           "domain is not set where its page is: Google Ads fills it in by default on the first "
                           "screen of the creation (website data source), before the page URL is asked, and it "
                           "cannot be changed once the conversion exists. Fix: create a new conversion and check "
                           "the domain on that first screen" % (r.get("conversionLabel"), "; ".join(why)))
    return out


def scope_container_settings(settings, tags, dests, notes):
    """A Google tag setting without destination is a container-wide setting (the container's Settings tab): it applies
    to the destinations connected to the container by destination tags. A Google tag loaded by a Google tag tag
    (__googtag, G- or AW-) loads gtag.js with its own Google tag settings, which these do not set."""
    loose = [x for x in settings if not x.get("destination") and x.get("label") != "processing step"]
    if not loose:
        return
    connected = sorted({t["destination"]["destination_id"] for t in dests})
    own = sorted({str((t.get("params") or {}).get("tagId")) for t in tags
                  if str(t.get("type") or "").lstrip("_") == "googtag" and (t.get("params") or {}).get("tagId")})
    for x in loose:
        x["applies_to"] = connected or "the container's destinations (no destination tag in this container)"
    notes.append("Google tag settings without destination (%s) are container-wide settings: they apply to the "
                 "destinations connected by destination tags (%s)%s." % (
                     ", ".join(sorted({x["label"] for x in loose})), ", ".join(connected) or "none in this container",
                     "; the Google tags loaded by a Google tag tag (%s) keep their own settings, read in their "
                     "product (GA4 data stream, Google Ads)" % ", ".join(own) if own else ""))


def setting_row(sid, kind, p, source):
    dest = p.get("instanceDestinationId")
    return {"id": sid, "type": kind, "label": SETTING_LABELS.get(kind, "processing step" if kind in CCD_STEPS
                                                                 else "unknown setting"),
            "destination": dest, "source": source, "summary": describe_setting(kind, p),
            "params": {k: v for k, v in p.items()}}


def _client_setting_params(t, macros):
    p = {}
    for k, v in t.items():
        if not k.startswith("vtp_"):
            continue
        k = k[4:]
        if k == "rules" and isinstance(v, list):  # cross-domain: ["list", "regex", ...]
            p[k] = [x for x in v[1:] if isinstance(x, str)]
        elif k == "conversionRules" and isinstance(v, list):
            p[k] = [dict(zip(x[1::2], x[2::2])) for x in v[1:] if isinstance(x, list) and x and x[0] == "map"]
        else:
            p[k] = _gtm_render(v, macros) if isinstance(v, list) else v
    return p


def destination_info(dest_id):
    pre = (dest_id or "").split("-")[0] + "-" if dest_id and "-" in dest_id else ""
    return {"destination_id": dest_id, "product": {"AW-": "Google Ads", "G-": "Google Analytics 4",
                                                     "DC-": "Floodlight / Campaign Manager 360"}.get(pre, "to confirm")}


BUILT_IN_LIKE = ("__e", "__u", "__f", "__aev", "__ctv", "__dbg", "__cid", "__hid", "__r", "__ehl", "__evl", "__sdl",
                 "__vis", "__tl", "__ytl", "__jel", "__lcl", "__cl", "__fsl", "__hl", "__gas_default")


GET_KEY_RE = re.compile(r"\.get\(\s*" + Q + r"([\w.\-]+)" + Q + r"\s*\)")


def keys_read_by_get(texts):
    """{data layer key: [tag ids]} for the keys that a tag's code reads itself, with dataLayer.get('key') (directly or
    through google_tag_manager[...].dataLayer): a data layer variable on that key is then not a leftover in effect."""
    out = {}
    for tid, txt in texts:
        for m in GET_KEY_RE.finditer(txt or ""):
            ids = out.setdefault(m.group(1), [])
            if str(tid) not in ids:
                ids.append(str(tid))
    return out


def _read_by_get_note(key, read):
    return " (its key %s is still read by dataLayer.get in tag(s) %s)" % (key, ", ".join(read[key])) if key in read else ""


def unused_client_variables(macros, tags, preds):
    """Variables (macros) that no tag, condition or used variable refers to: leftovers (an old cookie, a Universal
    Analytics setting), to watch. Types that GTM's built-in variables use (page URL, referrer, event, click and form
    variables, container ID...) are left out: an enabled built-in variable is compiled even when nothing uses it."""
    def refs(o, acc):
        if isinstance(o, list):
            if len(o) == 2 and o[0] == "macro" and isinstance(o[1], int):
                acc.add(o[1])
            for x in o:
                refs(x, acc)
        elif isinstance(o, dict):
            for x in o.values():
                refs(x, acc)
    used = set()
    refs(tags, used)
    refs(preds, used)
    todo = list(used)
    while todo:
        j = todo.pop()
        if 0 <= j < len(macros):
            more = set()
            refs(macros[j], more)
            for k in more - used:
                used.add(k)
                todo.append(k)
    # a data layer variable on a gtm.* key is how GTM compiles its built-in click, form and history variables
    unused = [j for j, m in enumerate(macros) if j not in used and m.get("function") not in BUILT_IN_LIKE
              and not (m.get("function") == "__v" and str(m.get("vtp_name", "")).startswith("gtm."))]
    if not unused:
        return []
    read = keys_read_by_get([(tg.get("tag_id", n), json.dumps(tg, ensure_ascii=False)) for n, tg in enumerate(tags)
                             if isinstance(tg, dict)])
    return ["variables no tag, condition or other variable uses (leftovers, to watch): %s" % "; ".join(
        "m%d %s%s" % (j, _gtm_macro_desc(macros[j], macros),
                      _read_by_get_note(macros[j].get("vtp_name"), read) if macros[j].get("function") == "__v" else "")
        for j in unused)]


def gtm_client(text, include_infra):
    i = text.index("var data = ") + len("var data = ")
    while text[i] != "{":
        i += 1
    data = json.loads(text[i:balanced_json(text, i)])
    r = data["resource"]
    macros, tags, preds, rules = r.get("macros", []), r.get("tags", []), r.get("predicates", []), r.get("rules", [])

    # Trigger groups and listeners: the client code only tests gtm.triggers against an ID. Resolve the ID to
    # what it means: a listener type, or the member triggers of a group (each member = the rule that adds
    # its listening __tg tag).
    listeners, groups, member_of = {}, {}, {}
    for j, t in enumerate(tags):
        uid, f = t.get("vtp_uniqueTriggerId"), t.get("function", "")
        if f == "__tg" and t.get("vtp_triggerIds"):
            groups[uid] = [x for x in t["vtp_triggerIds"][1:]]
        elif f == "__tg" and t.get("vtp_firingId"):
            member_of[j] = t["vtp_firingId"]
        elif uid and f in GTM_INFRA:
            listeners[uid] = f
    member_cond = {}
    for ru in rules:
        cl = {}
        for c in ru:
            cl.setdefault(c[0], []).extend(c[1:])
        for t in cl.get("add", []):
            if t in member_of:
                member_cond.setdefault(member_of[t], []).append((cl.get("if", []), cl.get("unless", [])))
    TRIG_RE = re.compile(r"\(\^\|,\)([0-9_]+)\(\$\|,\)")
    referenced = set()

    def trigger_meaning(uid):
        if uid in groups:
            parts = []
            for m in groups[uid]:
                alts = []
                for i_, u_ in member_cond.get(m, []):
                    s = " & ".join(pred_text(k, False) for k in i_)
                    if u_:
                        s += " UNLESS " + " | ".join(pred_text(k, False) for k in u_)
                    alts.append(s or "?")
                parts.append("(" + (" OR ".join(alts) if alts else "member %s not found" % m) + ")")
            return "trigger group %s: all of %s, fires once per page when all have occurred" % (uid, " + ".join(parts))
        if uid in listeners:
            return "listener %s %s" % (listeners[uid], uid)
        return None

    def pred_text(k, resolve=True):
        p = preds[k]
        op = GTM_OPS.get(p.get("function"), p.get("function"))
        s = "%s %s %s%s" % (_gtm_render(p.get("arg0"), macros), op, _gtm_render(p.get("arg1"), macros),
                            " (case-insensitive)" if p.get("ignore_case") else "")
        m = TRIG_RE.search(str(p.get("arg1"))) if p.get("function") == "_re" else None
        if resolve and m:
            referenced.add(m.group(1))
            meaning = trigger_meaning(m.group(1))
            if meaning:
                s = "[%s]" % meaning  # replaces the raw gtm.triggers regex, which says nothing by itself
        return s

    firing = {j: [] for j in range(len(tags))}
    blocking = {j: [] for j in range(len(tags))}
    suspect = {}  # predicate index -> {"fires": set of tag_ids, "blocks": set of tag_ids}
    for ru in rules:
        # a rule is a list of clauses: ["if", ...], ["unless", ...], ["add", ...], ["block", ...]
        clauses = {}
        for c in ru:
            clauses.setdefault(c[0], []).extend(c[1:])
        cond = {"if": [pred_text(k) for k in clauses.get("if", [])],
                "unless": [pred_text(k) for k in clauses.get("unless", [])]}
        for t in clauses.get("add", []):
            firing[t].append(cond)
        for t in clauses.get("block", []):
            blocking[t].append(cond)
        for k in clauses.get("if", []) + clauses.get("unless", []):
            if regex_under_plain_operator(preds[k].get("function"), preds[k].get("arg1")):
                u = suspect.setdefault(k, {"fires": set(), "blocks": set()})
                u["fires"].update(str(tags[t].get("tag_id")) for t in clauses.get("add", []))
                u["blocks"].update(str(tags[t].get("tag_id")) for t in clauses.get("block", []))

    out_tags, infra, google_rows, server_map, settings = [], 0, [], {}, []
    for j, t in enumerate(tags):
        f = t.get("function", "")
        if f.startswith(("__ogt_", "__ccd_")):
            settings.append(setting_row(str(t.get("tag_id")), f[2:], _client_setting_params(t, macros), "client code"))
            continue
        if f in GTM_INFRA:
            infra += 1
            if not include_infra:
                continue
        row = {"platform": "GTM", "id": str(t.get("tag_id")), "index": j, "name": None, "type": f,
               "infrastructure": f in GTM_INFRA,
               "status": "paused" if f == "__paused" else "active",
               # custom HTML kept whole: it must be read in full; settings tables too, since checks look for a
               # key missing from them (a cut table would hide the currency or transaction_id it holds)
               "params": {k[4:]: (str(_gtm_render(v, macros)) if k in WHOLE_PARAMS else short(_gtm_render(v, macros), 300))
                          for k, v in t.items() if k.startswith("vtp_")},
               "firing": firing[j], "blocking": blocking[j],
               "once": "once_per_load" if t.get("once_per_load") else ("once_per_event" if t.get("once_per_event") else "unlimited"),
               # native per-tag consent ("Additional consent checks"): list of required consent types
               "consent_native": [x for x in t["consent"][1:]] if isinstance(t.get("consent"), list) else None,
               "setup_tags": _gtm_tag_refs(t.get("setup_tags"), tags),
               "teardown_tags": _gtm_tag_refs(t.get("teardown_tags"), tags),
               "priority": t.get("priority"),
               "other_keys": sorted(k for k in t if not k.startswith("vtp_")
                                    and k not in ("function", "tag_id", "once_per_load", "once_per_event", "metadata",
                                                  "consent", "setup_tags", "teardown_tags", "priority"))}
        if f == "__paused":
            row["original_type"] = t.get("vtp_originalTagType")
        if f == "__html":
            row["hosts"] = hosts_in(str(_gtm_render(t.get("vtp_html"), None)))
        # signals: searched in the tag's own text and in the variables it references
        refs = set()
        _gtm_macro_closure(t, macros, refs)
        merge_signals(row, scan_signals(leaves(t) + "\n" + leaves([macros[n] for n in sorted(refs)])))
        setting_signals(row, {k[4:]: v for k, v in t.items() if k.startswith("vtp_") and not isinstance(v, (list, dict))})
        pairs = _gtm_param_pairs({k: v for k, v in t.items() if k.startswith("vtp_")}, macros)
        row["event_parameters"] = dict(pairs)
        awec = [_gtm_macro_desc(macros[n], macros) for n in sorted(refs) if macros[n].get("function") == "__awec"]
        if awec:
            add_signal(row, "user_data", "sends %s" % "; ".join(awec))
        up = _gtm_param_pairs(t.get("vtp_userProperties"), macros)
        personal_data_signals(row, [("user property", [(n, v, "") for n, v in up]),
                                    ("parameter", [(n, v, "") for n, v in pairs if (n, v) not in up])],
                              f in ("__googtag", "__gaawc", "__gaawe"))
        if f == "__awud":
            add_signal(row, "user_data", "Google Ads user-provided data event (enhanced conversions for leads)")
        if f in ("__googtag", "__gaawc", "__gaawe"):
            get = lambda k: t.get("vtp_" + k)
            params = dict(pairs)
            endpoint = params.get("server_container_url") or params.get("transport_url")
            mid = _gtm_render(get("tagId") or get("measurementId") or get("measurementIdOverride"), macros)
            extras = _google_extras(get, pairs, "; ".join(awec))
            if f == "__gaawe":
                extras["event"] = _gtm_render(get("eventName"), macros)
            google_rows.append((row, "gaawe" if f == "__gaawe" else "googtag", mid, endpoint, pairs, extras))
        elif str(t.get("vtp_enableTransportUrl")).lower() == "true" and t.get("vtp_transportUrl"):
            endpoint = _gtm_render(t.get("vtp_transportUrl"), macros)
            add_signal(row, "server_side", "tag sends its hits to the server endpoint %s" % endpoint)
            server_map.setdefault(endpoint, {"endpoint": endpoint, "declared_by": [], "measurement_ids": [],
                                             "hits": []})["hits"].append(
                {"tag_id": row["id"], "event": f, "parameters": dict(pairs)})
        out_tags.append(row)
    google_routing(google_rows, server_map)

    perms = data.get("permissions", {})
    for row in out_tags:
        p = perms.get(row["type"])
        if p:
            row["permissions"] = template_permissions(p)
    notes = ["Client code: tag, trigger and variable names are not in the file. The tag_id is the ID shown in the GTM interface.",
             "%d GTM infrastructure tags (listeners, trigger groups) %s." %
             (infra, "included" if include_infra else "excluded from the view")]
    unused = [u for u in sorted(set(listeners) | set(groups)) if u not in referenced]
    if unused:
        notes.append("Listeners and trigger groups that no tag uses (leftovers): %s."
                     % "; ".join("%s %s" % ("trigger group" if u in groups else listeners[u], u) for u in unused))
    # listeners that only paused tags use: leftovers with those tags (they still run on every page)
    by_status = {u: set() for u in listeners if u in referenced}
    for row in out_tags:
        if row.get("infrastructure"):
            continue
        txt = json.dumps([row.get("firing"), row.get("blocking")], ensure_ascii=False)
        for u in by_status:
            if re.search(r"listener \S+ %s\b" % re.escape(u), txt):
                by_status[u].add(row.get("status"))
    only_paused = [u for u, st in sorted(by_status.items()) if st == {"paused"}]
    if only_paused:
        notes.append("Listeners that only paused tags use (leftovers with those tags, they still run on every page): %s."
                     % "; ".join("%s %s" % (listeners[u], u) for u in only_paused))
    if groups:
        notes.append("Trigger groups are resolved in the conditions as [trigger group ID: all of (member) + "
                     "(member)]: check whether one member is the CMP's consent event (Step 5).")
    for row in out_tags:
        if row["type"].startswith("__dest_"):
            row["destination"] = destination_info(row["params"].get("destinationId"))
    if settings:
        notes.append("%d Google tag settings (__ogt_*, __ccd_*) are listed under google_tag_settings, not as tags; "
                     "__ccd_* come from the destination's own settings (Google Ads side) and are not in the export."
                     % len(settings))
    checks = ["regex pattern under a plain-text operator, never matches as intended (regex box unchecked?): "
              "%s%s%s" % (pred_text(k), "; fires tags " + ", ".join(sorted(u["fires"])) if u["fires"] else "",
                          "; blocks tags " + ", ".join(sorted(u["blocks"])) if u["blocks"] else "")
              for k, u in sorted(suspect.items())]
    checks += conversion_rule_checks(settings)
    checks += google_tag_checks(out_tags) + identical_tag_checks(out_tags) + endpoint_protocol_checks(out_tags)
    checks += blocker_checks(out_tags) + consent_vendor_checks(out_tags) + test_host_checks(out_tags)
    checks += trigger_group_consent_checks(out_tags)
    ph_checks, ph_notes = placeholder_checks(out_tags)
    checks += ph_checks
    notes += ph_notes
    checks += unused_client_variables(macros, tags, preds)
    variables = [{"id": "m%d" % i, "type": m.get("function"), "reads": _gtm_macro_desc(m, macros),
                  **({"code": _gtm_render(m.get("vtp_javascript"), macros)} if m.get("function") == "__jsm" else {}),
                  **({"params": {k[4:]: _gtm_render(v, macros) for k, v in sorted(m.items()) if k.startswith("vtp_")}}
                     if str(m.get("function", "")).startswith("__cvt_") else {})}
                 for i, m in enumerate(macros)]
    meta = {"container_version": r.get("version"), "tags_total": len(tags), "tags_infrastructure": infra,
            "macros": len(macros), "predicates": len(preds), "rules": len(rules),
            "_server_side": list(server_map.values()), "_checks": checks, "_variables": variables,
            "_settings": settings}
    notes.append("What each {{variable}} reads is in the 'variables' list of the view (--out); a JS variable shown "
                 "shortened carries its index [mN], its full code is in that list.")
    return meta, out_tags, [], notes, data


def _gtm_params(lst):
    out = {}
    for p in lst or []:
        k, t = p.get("key"), p.get("type")
        if t in ("TEMPLATE", "BOOLEAN", "INTEGER"):
            out[k] = p.get("value")
        else:
            # lists and maps kept whole: the view is read for what a tag sends (a cut user data list hid fields)
            out[k] = json.dumps(p.get("list") or p.get("map") or p, ensure_ascii=False)
    return out


def _gtm_filter_text(f):
    args = {p["key"]: p.get("value") for p in f.get("parameter", [])}
    neg = str(args.get("negate", "")).lower() == "true"
    return "%s%s %s %s" % ("NOT " if neg else "", args.get("arg0"), f.get("type"), args.get("arg1"))


def _export_pairs(params, variables, depth=0, seen=None):
    """Same as _gtm_param_pairs for an interface export: rows of the settings tables, following
    the {{Variable}} references."""
    out = []
    seen = set() if seen is None else seen
    for p in params or []:
        if p.get("type") == "MAP":
            d = {x.get("key"): x.get("value") for x in p.get("map", [])}
            name = d.get("parameter", d.get("name"))
            if name is not None and ("parameterValue" in d or "value" in d):
                out.append((name, d.get("parameterValue", d.get("value"))))
                continue
        out += _export_pairs(p.get("list"), variables, depth, seen)
        out += _export_pairs(p.get("map"), variables, depth, seen)
        m = re.match(r"^\{\{(.+)\}\}$", str(p.get("value", "")))
        if m and m.group(1) in variables and m.group(1) not in seen and depth < 3:
            seen.add(m.group(1))
            out += _export_pairs(variables[m.group(1)].get("parameter"), variables, depth + 1, seen)
    return out


def _export_refs(obj, variables, acc, depth=0):
    for name in re.findall(r"\{\{([^{}]+)\}\}", leaves(obj)):
        if name in variables and name not in acc and depth < 4:
            acc.add(name)
            _export_refs(variables[name], variables, acc, depth + 1)



# Server containers: clients receive the requests, transformations change the event data each tag receives
# (Google, server-side transformations: allow, augment, exclude; default order Allow, Augment, Exclude).
TRANSFO_KINDS = {"tf_exclude_params": "Exclude parameters", "tf_allow_params": "Allow parameters (allowlist)",
                 "tf_augment_event": "Augment event"}
CLIENT_KINDS = {"gaaw_client": "GA4 client"}


def _list_values(p, key):
    """Values of a LIST of MAPs, e.g. excludedParamsTable -> [excludedParams values]."""
    out = []
    for m in (p or {}).get("list") or []:
        d = {x.get("key"): x.get("value") for x in m.get("map", [])}
        if key in d:
            out.append(d[key])
    return out


def _client_row(c):
    params = {}
    for p in c.get("parameter", []) or []:
        params[p.get("key")] = p.get("value") if "value" in p else (p.get("list") or p.get("map"))
    typ = c.get("type")
    bits = []
    if typ == "gaaw_client":
        bits.append("default paths %s" % ("on" if _truthy(params.get("activateDefaultPaths")) else "off"))
        cm = params.get("cookieManagement")
        if cm == "server" and params.get("cookieName"):
            age = params.get("cookieMaxAgeInSec")
            bits.append("cookie %s managed by the server (domain %s, max age %s)" % (
                params.get("cookieName"), params.get("cookieDomain") or "auto",
                "%s days" % (int(age) // 86400) if str(age or "").isdigit() else age or "default"))
        elif cm:
            bits.append("cookie management: %s" % cm)
    return {"id": str(c.get("clientId")), "name": c.get("name"), "type": typ,
            "kind": CLIENT_KINDS.get(typ, "custom or other client"), "priority": (c.get("priority") or {}).get("value"),
            "settings": params, "summary": "; ".join(bits) or "settings in 'settings'"}


def server_transformations(cv, tag_rows):
    """Transformations of a server container, what each does and which tags of the export it touches.
    Also writes, on each tag row, the transformations that touch it ('transformations')."""
    by_name = {}
    for r in tag_rows:
        by_name.setdefault(r.get("name"), []).append(r)
    out, notes = [], []
    for tf in cv.get("transformation", []) or []:
        prm = {p.get("key"): p for p in tf.get("parameter", []) or []}
        typ = tf.get("type")
        val = lambda k: (prm.get(k) or {}).get("value")
        all_except = _truthy(val("allTagsExcept"))
        named = [d.get("tagReference") for d in ({x.get("key"): x.get("value") for x in m.get("map", [])}
                                                 for m in (prm.get("affectedTags") or {}).get("list") or [])]
        types = []
        for m in (prm.get("affectedTagTypes") or {}).get("list") or []:
            d = {x.get("key"): x for x in m.get("map", [])}
            exc = [e for e in _list_values(d.get("tagTypeExceptions"), "tagReference")]
            types.append({"type": (d.get("tagType") or {}).get("value"), "except_tags": exc})
        listed = bool(named or types)
        cond = val("booleanExpressionString") if _truthy(val("matchingConditionsEnabled")) else None
        row = {"id": str(tf.get("transformationId")), "name": tf.get("name"), "type": typ,
               "kind": TRANSFO_KINDS.get(typ, "unknown type (read the export)"),
               "excluded": _list_values(prm.get("excludedParamsTable"), "excludedParams"),
               "allowed": _list_values(prm.get("allowedParamsTable"), "allowedParams")
               or _list_values(prm.get("allowedParamsTable"), "allowedParam"),
               "augment": [{"parameter": n, "value": v} for n, v in zip(
                   _list_values(prm.get("augmentEventTable"), "paramName"),
                   _list_values(prm.get("augmentEventTable"), "paramValue"))],
               # nothing listed: Google applies a transformation to all tags by default
               "affected_tags_mode": ("all tags" if not listed else
                                      "all tags except the listed ones" if all_except else "only the listed tags"),
               "listed_tags": named, "listed_tag_types": types, "condition": cond,
               "priority": (tf.get("priority") or {}).get("value") if isinstance(tf.get("priority"), dict)
               else tf.get("priority")}
        missing = [n for n in named if n not in by_name]
        if missing:
            row["listed_tags_not_found"] = missing
            notes.append("Transformation %s names tag(s) absent from the export: %s (renamed or deleted tag: "
                         "check the transformation in the interface)." % (row["id"], ", ".join(missing)))
        unknown = [k for k in prm if k not in ("excludedParamsTable", "allowedParamsTable", "augmentEventTable",
                                               "matchingConditionsEnabled", "allTagsExcept", "booleanExpressionString",
                                               "affectedTags", "affectedTagTypes")]
        if unknown or typ not in TRANSFO_KINDS:
            row["other_parameters"] = {k: prm[k].get("value", prm[k].get("list")) for k in unknown}
        what = ("removes " + ", ".join(row["excluded"]) if row["excluded"] else
                "keeps only " + ", ".join(row["allowed"]) + " (drops every other parameter, even those Google "
                "tags need)" if row["allowed"] else
                "sets " + ", ".join("%s = %s" % (a["parameter"], a["value"]) for a in row["augment"])
                if row["augment"] else row["kind"])
        touched = []
        for r in tag_rows:
            in_list = r.get("name") in named or any(
                r.get("type") == ty["type"] and r.get("name") not in ty["except_tags"] for ty in types)
            hit = True if not listed else (not in_list) if all_except else in_list
            if hit:
                touched.append(r["id"])
                r.setdefault("transformations", []).append(
                    "%s %s: %s%s" % (row["id"], row["kind"], what, " when " + cond if cond else ""))
        row["touches_tags"] = touched
        row["summary"] = "%s -> %s%s%s: %s" % (
            what, row["affected_tags_mode"],
            "" if not listed else " (%s)" % "; ".join(
                ["tag " + n for n in named] +
                ["type %s%s" % (ty["type"], " except " + ", ".join(ty["except_tags"]) if ty["except_tags"] else "")
                 for ty in types]),
            ", when " + cond if cond else "",
            "touches tags " + ", ".join(touched) if touched else "touches no tag of this export")
        out.append(row)
    if out:
        notes.append("Transformations change the event data the tags receive (default order Allow, Augment, Exclude; a "
                     "priority changes it). Each tag lists the ones that touch it ('transformations' in --out). Whether "
                     "a trigger or a variable reads the original or the transformed data is not documented by Google: "
                     "check in Preview (Show Original) before concluding a condition is blind to a removed parameter.")
    return out, notes



# Server containers (usageContext SERVER). Built-in triggers are not in the export: named from their ID.
BUILTIN_TRIGGERS = {"2147479553": ("All Pages", "built-in, web: every page load"),
                    "2147479572": ("Consent Initialization - All Pages", "built-in, web"),
                    "2147479573": ("Initialization - All Pages", "built-in, web"),
                    "2147479574": ("All Pages", "built-in, server: page_view events from any client")}
# Google's own server tag types: what each does
NATIVE_SERVER_TAGS = {"sgtmgaaw": "GA4 tag (server): sends the event to Google Analytics",
                      "sgtmadsct": "Google Ads conversion tag (server)",
                      "sgtmadsremarket": "Google Ads remarketing tag (server)",
                      "sgtmawud": "Google Ads user-provided data event (server): sends user_data to Google Ads",
                      "sgtmadscl": "Conversion Linker (server): sets the Google click ID cookies",
                      "sgtmfloodlight": "Floodlight tag (server)"}
CONSENT_KEY = re.compile(r"consent|vendor|purpose|\bgcs\b|\bgcd\b|\bcmp\b|tcf|didomi|axeptio|onetrust|cookiebot", re.I)


def _template_section(td, name):
    m = re.search(r"^___%s___\s*(.*?)(?=^___[A-Z_]+___|\Z)" % name, td or "", re.S | re.M)
    return m.group(1) if m else ""


def server_template_info(cv):
    """What each server template does, read in its code and permissions, keyed by the tag type that uses it
    (cvt_<containerId>_<templateId>, or cvt_<galleryTemplateId> for a gallery template)."""
    cid, out = str(cv.get("containerId", "")), {}
    for ct in cv.get("customTemplate", []) or []:
        td = ct.get("templateData", "") or ""
        code = _template_section(td, "SANDBOXED_JS_FOR_SERVER")
        if not code:
            continue
        apis = set(re.findall(r"require\(\s*['\"](\w+)['\"]\s*\)", code))
        hosts, cookies, any_url = set(), set(), False
        try:
            perms = json.loads(_template_section(td, "SERVER_PERMISSIONS") or "[]")
        except ValueError:
            perms = []
        for pm in perms if isinstance(perms, list) else []:
            inst = pm.get("instance") or {}
            pid = (inst.get("key") or {}).get("publicId")
            prm = {x.get("key"): x.get("value") or {} for x in inst.get("param", []) or []}
            if pid == "send_http":
                any_url = any_url or (prm.get("allowedUrls") or {}).get("string") == "any"
                hosts |= {urlparse(i.get("string", "")).netloc for i in (prm.get("urls") or {}).get("listItem", []) or []}
            if pid == "set_cookies":
                for i in (prm.get("allowedCookies") or {}).get("listItem", []) or []:
                    d = dict(zip([k.get("string") for k in i.get("mapKey", [])], [v.get("string") for v in i.get("mapValue", [])]))
                    if d.get("name"):
                        cookies.add(d["name"])
        # addresses written in the code itself, comments left out (licence headers and docs cite other sites)
        bare = re.sub(r"/\*.*?\*/|(?<![:'\"\w])//[^\n]*", "", code, flags=re.S)
        hosts |= {urlparse(u).netloc for u in re.findall(r"https?://[^\s'\"`)\\]+", bare)}
        hosts = sorted(h for h in hosts if h)
        if any_url:
            hosts.append("any address (permission send_http: any)")
        cookies = sorted(cookies)
        info = {"template": ct.get("name"), "apis": sorted(apis), "hosts": hosts, "cookies": cookies,
                "reads": template_reads(code)}
        types = ["cvt_%s_%s" % (cid, ct.get("templateId")), "cvt_%s" % ct.get("templateId")]
        gid = (ct.get("galleryReference") or {}).get("galleryTemplateId")
        if gid:
            types.append("cvt_" + gid)
        for ty in types:
            out[ty] = info
        info["types"] = types
    return out


# API versions written in a template's code (piste G14). A vendor retires its API versions on its own calendar: a
# container that never changes can stop working. Hosts tell the vendor; the version is read in the URL path, in a
# version header (LinkedIn) or in a version constant of a code that calls the vendor's host.
API_VERSION_HOSTS = [  # (vendor, host fragment, API, regex of the version in the path after the host, or None)
    ("LinkedIn", "api.linkedin.com", "Marketing API (Conversions API)", None),
    ("Meta", "graph.facebook.com", "Graph API (Conversions API)", r"graph\.facebook\.com/(v\d+\.\d+)"),
    ("TikTok", "business-api.tiktok.com", "Events API", r"business-api\.tiktok\.com/open_api/(v\d+(?:\.\d+)?)"),
    ("Pinterest", "api.pinterest.com", "API for Conversions", r"api\.pinterest\.com/(v\d+)"),
    ("Snap", "tr.snapchat.com", "Conversions API", r"tr\.snapchat\.com/(v\d+)"),
    ("Google", "googleads.googleapis.com", "Google Ads API", r"googleads\.googleapis\.com/(v\d+)"),
    ("Reddit", "ads-api.reddit.com", "Conversions API", r"ads-api\.reddit\.com/api/(v\d+(?:\.\d+)?)"),
    ("Microsoft", "capi.uet.microsoft.com", "UET Conversions API", r"capi\.uet\.microsoft\.com/(v\d+)"),
]
_LINKEDIN_HEADER = re.compile(r"""['"]?linkedin-version['"]?\s*[:,]\s*(?:['"](\d{6})['"]|data\.(\w+))""", re.I)
_VERSION_CONST = re.compile(r"""\b(\w*version\w*)\s*=\s*['"](v\d+(?:\.\d+)?|\d{6})['"]""", re.I)


def template_api_versions(code):
    """[{vendor, api, version, where, field}] read in a template's code, comments left out. "field" names the tag
    setting the version comes from (data.<field>), when the code does not write it."""
    bare = re.sub(r"/\*.*?\*/|(?<![:'\"\w])//[^\n]*", "", code or "", flags=re.S)
    low = bare.lower()
    out, seen = [], set()

    def add(vendor, api, version, where, field=""):
        k = (vendor, version, field)
        if k not in seen:
            seen.add(k)
            out.append({"vendor": vendor, "api": api, "version": version, "where": where, "field": field})
    for m in _LINKEDIN_HEADER.finditer(bare):
        add("LinkedIn", "Marketing API (Conversions API)", m.group(1) or "", "header LinkedIn-Version",
            "" if m.group(1) else m.group(2))
    for vendor, host, api, rx in API_VERSION_HOSTS:
        if host not in low:
            continue
        if rx:
            for v in re.findall(rx, bare, re.I):
                add(vendor, api, v, "URL path")
        if not any(x["vendor"] == vendor for x in out):  # version kept in a constant and joined to the host
            for name, v in _VERSION_CONST.findall(bare):
                if vendor != "LinkedIn" or re.fullmatch(r"\d{6}", v):
                    add(vendor, api, v, "constant " + name)
    return out


def _months_before(version, ref_date):
    """Months between a LinkedIn version YYYYMM and a date (YYYY-MM-DD...), or None."""
    if not re.fullmatch(r"\d{6}", version or "") or not re.match(r"\d{4}-\d{2}", ref_date or ""):
        return None
    return (int(ref_date[:4]) * 12 + int(ref_date[5:7])) - (int(version[:4]) * 12 + int(version[4:6]))


def api_version_report(cv, tags, ref_date):
    """Adds api_versions to the templates of an export and to the tags that use them; returns (notes, checks)."""
    cid = str(cv.get("containerId", ""))
    by_type, rows = {}, []
    for ct in cv.get("customTemplate", []) or []:
        td = ct.get("templateData", "") or ""
        code = _template_section(td, "SANDBOXED_JS_FOR_SERVER") or _template_section(td, "SANDBOXED_JS_FOR_WEB_TEMPLATE")
        found = template_api_versions(code)
        if not found:
            continue
        types = ["cvt_%s_%s" % (cid, ct.get("templateId")), "cvt_%s" % ct.get("templateId")]
        gid = (ct.get("galleryReference") or {}).get("galleryTemplateId")
        if gid:
            types.append("cvt_" + gid)
        users = [t for t in tags if t.get("type") in types]
        rec = {"template": ct.get("name"), "id": types[0], "api_versions": found,
               "gallery": (ct.get("galleryReference") or {}).get("repository"),
               "gallery_version": ((ct.get("galleryReference") or {}).get("version") or "")[:12],
               "used_by": [t["id"] for t in users], "active_users": [t["id"] for t in users if t.get("status") == "active"]}
        rows.append(rec)
        for t in users:
            tv = []
            for x in found:
                y = dict(x)
                if y["field"]:
                    y["version"] = str((t.get("params") or {}).get(y["field"], "")) or "(field empty)"
                tv.append(y)
            t["api_versions"] = tv
    notes, checks = [], []
    if rows:
        notes.append("API versions written in templates (a vendor retires them on its own calendar, even if the container "
                     "never changes; compare with each vendor's list, references/server_side_user_data_consent_apis.md, "
                     "section 2c): " + "; ".join(
                         "%s: %s (%s)" % (r["template"], ", ".join("%s %s %s" % (x["vendor"], x["where"], x["version"] or
                                                                                  "from field " + x["field"]) for x in r["api_versions"]),
                                          ("used by tag(s) " + ", ".join(r["used_by"])) if r["used_by"] else "used by no tag")
                         for r in rows))
    for r in rows:
        for x in r["api_versions"]:
            if x["vendor"] != "LinkedIn":
                continue
            versions = sorted({t_v["version"] for t in tags if t["id"] in r["active_users"]
                               for t_v in t.get("api_versions", []) if t_v["vendor"] == "LinkedIn"}) or [x["version"]]
            for v in versions:
                age = _months_before(v, ref_date)
                if age is not None and age >= 12 and r["active_users"]:
                    checks.append("LinkedIn-Version %s in template %s, used by active tag(s) %s: %d months before %s; "
                                  "LinkedIn keeps each version about one year, so requests are probably refused (error on "
                                  "a retired version): read the response in the server preview, update the template "
                                  "(references/server_side_user_data_consent_apis.md, section 2c)" % (
                                      v, r["template"], ", ".join(r["active_users"]), age, ref_date[:10]))
    return rows, notes, checks


def server_tag_signals(row, typ, info):
    """Signals of a server tag: where it sends, what user data, what it sets in the browser."""
    if typ in NATIVE_SERVER_TAGS:
        add_signal(row, "user_data" if typ == "sgtmawud" else "server_side", NATIVE_SERVER_TAGS[typ])
        return
    if not info:
        return
    a = set(info["apis"])
    if "sendHttpRequest" in a:
        add_signal(row, "server_side", "sends server to server (sendHttpRequest) to %s" % (
            ", ".join(info["hosts"]) if info["hosts"] else "an address built from its settings (not written in the code)"))
    if "sendPixelFromBrowser" in a:
        add_signal(row, "server_side", "returns a pixel for the browser to call (sendPixelFromBrowser): a browser request "
                   "to the vendor, visible in a live check")
    if "setCookie" in a:
        add_signal(row, "server_side", "sets cookies from the server (setCookie)%s" % (
            ": " + ", ".join(info["cookies"]) if info["cookies"] else ""))
    if "BigQuery" in a:
        add_signal(row, "server_side", "writes to BigQuery")
    sent = [x for x in info["reads"]]
    if sent:
        add_signal(row, "user_data", "its template reads %s (sent to the vendor if the tag maps it)" % ", ".join(sent))


def template_reads(code, keys=("ip_override", "user_agent", "user_data")):
    """Event data keys a server template reads (getEventData('user_data...'), eventData.user_data, ['user_data']):
    a key only written as the name of a field it builds ({user_data: {...}} for the vendor) is not read."""
    bare = re.sub(r"/\*.*?\*/|(?<![:'\"\w])//[^\n]*", "", code or "", flags=re.S)
    out = []
    for k in keys:
        if re.search(r"getEventData\(\s*" + Q + re.escape(k) + r"\b|\.%s\b(?!\s*(?::|=(?!=)))|\[\s*%s%s%s\s*\](?!\s*=(?!=))" % (
                re.escape(k), Q, re.escape(k), Q), bare):
            out.append(k)
    return out


def unused_export_elements(cv, transformations):
    """Triggers, variables and templates of an export that nothing uses (leftovers)."""
    tags, trigs, variables = cv.get("tag", []) or [], cv.get("trigger", []) or [], cv.get("variable", []) or []
    used_trig = {str(x) for tg in tags for k in ("firingTriggerId", "blockingTriggerId") for x in tg.get(k, []) or []}
    for tr in trigs:  # members of a trigger group
        if tr.get("type") == "TRIGGER_GROUP":
            used_trig |= {str(x.get("value")) for p in tr.get("parameter", []) for x in p.get("list", []) or []}
    out = []
    ut = ["%s#%s" % (tr.get("name"), tr.get("triggerId")) for tr in trigs if str(tr.get("triggerId")) not in used_trig]
    if ut:
        out.append("triggers used by no tag: " + ", ".join(ut))
    texts = {("tag", tg.get("tagId")): leaves(tg) for tg in tags}
    texts.update({("trigger", tr.get("triggerId")): leaves(tr) for tr in trigs})
    texts.update({("variable", v.get("variableId")): leaves(v.get("parameter")) for v in variables})
    texts.update({("transformation", x.get("transformationId")): leaves(x) for x in cv.get("transformation", []) or []})
    texts.update({("client", x.get("clientId")): leaves(x) for x in cv.get("client", []) or []})
    read = keys_read_by_get([(k[1], txt) for k, txt in texts.items() if k[0] == "tag"])
    def dl_key(v):
        return next((str(p.get("value")) for p in v.get("parameter", []) or [] if p.get("key") == "name"), None) \
            if v.get("type") == "v" else None
    uv = [v.get("name") + _read_by_get_note(dl_key(v), read) for v in variables
          if not any("{{%s}}" % v.get("name") in txt for key, txt in texts.items() if key != ("variable", v.get("variableId")))]
    if uv:
        out.append("variables referenced nowhere: " + ", ".join(uv))
    # in cascade: variables referenced only by unused triggers or by such variables (leftovers with them)
    unused_trig = {str(tr.get("triggerId")) for tr in trigs if str(tr.get("triggerId")) not in used_trig}
    live = {k: txt for k, txt in texts.items() if not (k[0] == "trigger" and str(k[1]) in unused_trig) and k[0] != "variable"}
    reached, todo = set(), [txt for txt in live.values()]
    vtext = {v.get("name"): texts[("variable", v.get("variableId"))] for v in variables}
    while todo:
        txt = todo.pop()
        for name, vt in vtext.items():
            if name not in reached and "{{%s}}" % name in txt:
                reached.add(name)
                todo.append(vt)
    bare = [x.split(" (its key")[0] for x in uv]
    cascade = [v.get("name") for v in variables if v.get("name") not in reached and v.get("name") not in bare]
    if cascade:
        out.append("variables used only by unused triggers or unused variables: " + ", ".join(cascade))
    cid = str(cv.get("containerId", ""))
    used_types = {x.get("type") for x in tags + variables + (cv.get("client", []) or [])}
    utp = []
    for ct in cv.get("customTemplate", []) or []:
        # the tag type is cvt_<containerId>_<templateId> (cvt_<templateId> in some exports), or cvt_<galleryTemplateId>
        types = {"cvt_%s_%s" % (cid, ct.get("templateId")), "cvt_%s" % ct.get("templateId")}
        gid = (ct.get("galleryReference") or {}).get("galleryTemplateId")
        if gid:
            types.add("cvt_" + gid)
        if not types & used_types:
            utp.append(ct.get("name"))
    if utp:
        out.append("templates used by no tag or variable: " + ", ".join(utp))
    return ["unused elements (leftovers): " + "; ".join(out)] if out else []


def transformation_checks(cv, transformations, variables):
    """Event data a tag or a trigger reads that a transformation removes (exclude) or does not keep (allow)."""
    def keypaths(obj):
        refs = set()
        _export_refs(obj, variables, refs)
        return sorted((n, str(_gtm_params(variables[n].get("parameter")).get("keyPath") or ""))
                      for n in refs if variables[n].get("type") == "ed")

    def removed_by(tf, key):
        top = key.split(".")[0]
        if tf["excluded"]:
            return any(key == x or key.startswith(x + ".") for x in tf["excluded"])
        if tf["allowed"]:
            return top not in tf["allowed"]
        return False
    checks = []
    raw_tags = {str(x.get("tagId")): x for x in cv.get("tag", []) or []}
    for tf in transformations:
        readers = {}  # (key, variable) -> tags
        for tid in tf["touches_tags"]:
            for name, key in keypaths(raw_tags.get(tid, {}).get("parameter")):
                if key and removed_by(tf, key):
                    readers.setdefault((key, name), []).append(tid)
        for (key, name), tids in sorted(readers.items()):
            checks.append("tag(s) %s read event data '%s' (variable %s) that transformation %s removes for them: "
                          "probably empty when they run (to confirm in Preview)" % (", ".join(tids), key, name, tf["id"]))
        trig_hits = []
        for tr in cv.get("trigger", []) or []:
            keys = [key for _, key in keypaths([tr.get(k) for k in ("filter", "customEventFilter")]) if key and removed_by(tf, key)]
            if keys:
                trig_hits.append("%s#%s (%s)" % (tr.get("name"), tr.get("triggerId"), ", ".join(sorted(set(keys)))))
        if trig_hits:
            checks.append("triggers read event data that transformation %s removes: %s. Google does not document whether "
                          "triggers see the original data: check in Preview that these conditions still work"
                          % (tf["id"], "; ".join(trig_hits)))
    return checks

def gtm_export(d, include_infra):
    cv = d.get("containerVersion", d)
    trig = {t["triggerId"]: t for t in cv.get("trigger", [])}
    variables = {v.get("name"): v for v in cv.get("variable", [])}
    google_rows, server_map = [], {}

    server = "SERVER" in (((cv.get("container") or {}).get("usageContext")) or [])
    tinfo = server_template_info(cv) if server else {}

    def trig_view(tid):
        b = BUILTIN_TRIGGERS.get(str(tid))
        t = trig.get(tid, {"name": b[0], "type": b[1] + " (named from its ID)"} if b else {"name": "?", "type": "?"})
        conds = [_gtm_filter_text(f) for k in ("customEventFilter", "filter") for f in t.get(k, [])]
        typ = t.get("type")
        if server and typ == "ALWAYS":  # a server custom trigger: its conditions decide, not "always"
            typ = "custom (server: fires when its conditions hold)"
        row = {"id": tid, "name": t.get("name"), "type": typ, "conditions": conds}
        if t.get("type") == "TRIGGER_GROUP":
            row["group_of"] = [x["value"] for p in t.get("parameter", []) for x in p.get("list", [])]
        return row

    tags = []
    for t in cv.get("tag", []):
        cs = t.get("consentSettings", {}) or {}
        params = _gtm_params(t.get("parameter"))
        row = {"platform": "GTM", "id": str(t.get("tagId")), "name": t.get("name"), "type": t.get("type"),
                     "status": "paused" if t.get("paused") else "active",
                     "params": params,
                     "firing": [trig_view(x) for x in t.get("firingTriggerId", [])],
                     "blocking": [trig_view(x) for x in t.get("blockingTriggerId", [])],
                     "once": t.get("tagFiringOption"), "priority": (t.get("priority") or {}).get("value"),
                     "consent_native": cs.get("consentStatus"),
                     "consent_types": [x.get("value") for x in (cs.get("consentType") or {}).get("list", [])],
                     "setup_tags": [x.get("tagName") for x in t.get("setupTag", [])],
                     "teardown_tags": [x.get("tagName") for x in t.get("teardownTag", [])],
                     "hosts": hosts_in(str(params.get("html", ""))) if t.get("type") == "html" else []}
        refs = set()
        _export_refs(t.get("parameter"), variables, refs)
        merge_signals(row, scan_signals(leaves(t.get("parameter")) + "\n"
                                        + leaves([variables[n].get("parameter") for n in sorted(refs)])))
        scalars = {p.get("key"): p.get("value") for p in t.get("parameter", []) if "value" in p}
        setting_signals(row, scalars)
        pairs = _export_pairs(t.get("parameter"), variables)
        row["event_parameters"] = dict(pairs)
        awec = ["%s (%s)" % (n, short(json.dumps(_gtm_params(variables[n].get("parameter")), ensure_ascii=False), 160))
                for n in sorted(refs) if variables[n].get("type") == "awec"]
        if awec:
            add_signal(row, "user_data", "sends user-provided data variable " + "; ".join(awec))
        typ = t.get("type")

        def src(v):
            m = re.match(r"^\{\{(.+)\}\}$", str(v))
            return EXPORT_VAR_KINDS.get(variables[m.group(1)].get("type"), "") if m and m.group(1) in variables else ""
        up = _export_pairs([p for p in t.get("parameter", []) if p.get("key") == "userProperties"], variables)
        personal_data_signals(row, [("user property", [(n, v, src(v)) for n, v in up]),
                                    ("parameter", [(n, v, src(v)) for n, v in pairs if (n, v) not in up])],
                              typ in ("googtag", "gaawc", "gaawe"))
        if typ == "awud":
            add_signal(row, "user_data", "Google Ads user-provided data event (enhanced conversions for leads)")
        if server:
            server_tag_signals(row, typ, tinfo.get(typ))
            if tinfo.get(typ):
                row["hosts"] = tinfo[typ]["hosts"]
                row["template"] = tinfo[typ]["template"]
            for tid in [x for k in ("firingTriggerId", "blockingTriggerId") for x in t.get(k, []) or []]:
                keys = []
                for f in [f for k in ("customEventFilter", "filter") for f in trig.get(tid, {}).get(k, []) or []]:
                    refs_f = set()
                    _export_refs(f, variables, refs_f)
                    for n in refs_f:
                        kp = str(_gtm_params(variables[n].get("parameter")).get("keyPath") or "")
                        if variables[n].get("type") == "ed" and (CONSENT_KEY.search(kp) or CONSENT_KEY.search(n)):
                            keys.append(kp or n)
                if keys:
                    add_signal(row, "consent_api", "consent read in the event data (%s) by its %s trigger %s#%s" % (
                        ", ".join(sorted(set(keys))), "blocking" if tid in (t.get("blockingTriggerId") or []) else "firing",
                        trig.get(tid, {}).get("name"), tid))
        if typ in ("googtag", "gaawc", "gaawe") and not t.get("paused"):
            get = scalars.get
            pd = dict(pairs)
            endpoint = pd.get("server_container_url") or pd.get("transport_url")
            mid = get("tagId") or get("measurementId") or get("measurementIdOverride")
            m = re.match(r"^\{\{(.+)\}\}$", str(mid))
            if m and m.group(1) in variables:  # a constant variable holding the measurement ID
                mid = _gtm_params(variables[m.group(1)].get("parameter")).get("value", mid)
            extras = _google_extras(get, pairs, "; ".join(awec))
            if typ == "gaawe":
                extras["event"] = get("eventName")
            google_rows.append((row, "gaawe" if typ == "gaawe" else "googtag", mid, endpoint, pairs, extras))
        elif str(scalars.get("enableTransportUrl")).lower() == "true" and scalars.get("transportUrl"):
            endpoint = scalars["transportUrl"]
            add_signal(row, "server_side", "tag sends its hits to the server endpoint %s" % endpoint)
            server_map.setdefault(endpoint, {"endpoint": endpoint, "declared_by": [], "measurement_ids": [],
                                             "hits": []})["hits"].append(
                {"tag_id": row["id"], "event": typ, "parameters": dict(pairs)})
        tags.append(row)
    google_routing(google_rows, server_map)
    cid = str(cv.get("containerId", ""))
    templates = [{"id": "cvt_%s_%s" % (cid, c.get("templateId")), "name": c.get("name"),
                  "gallery": (c.get("galleryReference") or {}).get("repository"),
                  "gallery_id": (c.get("galleryReference") or {}).get("galleryTemplateId")}
                 for c in cv.get("customTemplate", [])]
    tviews = [trig_view(k) for k in trig]
    use = {}
    for t in cv.get("tag", []):
        for key, verb in (("firingTriggerId", "fires"), ("blockingTriggerId", "blocks")):
            for tid in t.get(key, []) or []:
                use.setdefault(tid, {"fires": [], "blocks": []})[verb].append(str(t.get("tagId")))
    checks = []
    for tid, t in trig.items():
        for f in [f for k in ("customEventFilter", "filter", "autoEventFilter") for f in t.get(k, []) or []]:
            args = {p["key"]: p.get("value") for p in f.get("parameter", [])}
            if regex_under_plain_operator(f.get("type"), args.get("arg1")):
                u = use.get(tid, {"fires": [], "blocks": []})
                checks.append("regex pattern under a plain-text operator, never matches as intended (regex box "
                              "unchecked?): trigger %s#%s: %s%s%s" % (
                                  t.get("name"), tid, _gtm_filter_text(f),
                                  "; fires tags " + ", ".join(u["fires"]) if u["fires"] else "",
                                  "; blocks tags " + ", ".join(u["blocks"]) if u["blocks"] else
                                  ("" if u["fires"] else "; used by no tag")))
    settings = []
    for g in cv.get("gtagConfig", []) or []:
        p = {}
        for prm in g.get("parameter", []) or []:
            if prm.get("key") == "rules" and prm.get("type") == "LIST":  # cross-domain rules
                p["rules"] = ["%s %s" % ({x["key"]: x.get("value") for x in m.get("map", [])}.get("matchType"),
                                         {x["key"]: x.get("value") for x in m.get("map", [])}.get("matchValue"))
                              for m in prm.get("list", [])]
            else:
                p[prm.get("key")] = prm.get("value") if prm.get("type") in ("TEMPLATE", "BOOLEAN", "INTEGER") \
                    else _gtm_params([prm]).get(prm.get("key"))
        settings.append(setting_row(str(g.get("gtagConfigId")), g.get("type"), p, "export"))
    for row in tags:
        if str(row["type"]).startswith("dest_"):
            row["destination"] = destination_info(row["params"].get("destinationId"))
    clients = [_client_row(x) for x in cv.get("client", []) or []]
    transformations, tf_notes = server_transformations(cv, tags)
    checks += transformation_checks(cv, transformations, variables)
    checks += unused_export_elements(cv, transformations)
    checks += google_tag_checks(tags) + identical_tag_checks(tags) + endpoint_protocol_checks(tags)
    checks += blocker_checks(tags) + consent_vendor_checks(tags) + test_host_checks(tags)
    checks += trigger_group_consent_checks(tags, {str(k): trig_view(k) for k in trig})
    ph_checks, ph_notes = placeholder_checks(tags)
    checks += ph_checks
    api_rows, api_notes, api_checks = api_version_report(cv, tags, str(d.get("exportTime") or "") or datetime.date.today().isoformat())
    checks += api_checks
    for t in templates:
        for r in api_rows:
            if r["id"] == t["id"]:
                t["api_versions"], t["used_by"] = r["api_versions"], r["used_by"]
    c = cv.get("container", {})
    meta = {"container_public_id": c.get("publicId"), "container_name": c.get("name"),
            "usage_context": c.get("usageContext"), "_clients": clients, "_transformations": transformations,
            "version_id": cv.get("containerVersionId"), "version_name": cv.get("name"),
            "export_time": d.get("exportTime"), "tags_total": len(tags), "triggers": len(trig), "variables": len(cv.get("variable", [])),
            "custom_templates": templates, "_server_side": list(server_map.values()), "_checks": checks,
            "_settings": settings,
            "_variables": [{"id": v.get("variableId"), "name": v.get("name"), "type": v.get("type"),
                            "params": _gtm_params(v.get("parameter"))} for v in cv.get("variable", [])]}
    notes = ["Interface export: names, triggers, blockers and native consent settings are available.",
             "What each {{Variable}} reads is in the 'variables' list of the view (--out).",
             "Infrastructure tags (listeners) do not exist in an export: the tag count differs from the client code."]
    notes += tf_notes + ph_notes + api_notes
    if server:
        notes.append("Server container: tags receive the event data built by a client; triggers fire on the client and "
                     "the event name (Client Name, Event Name). Read the method in "
                     "references/server_side_user_data_consent_apis.md section 2b before the findings.")
    return meta, tags, tviews, notes, cv


# -------------------------------------------------------------------------- MTM
MTM_CONSENT_KEYS = ("requireConsent", "requireCookieConsent", "requireConsentForRestrictedData", "setConsentGiven",
                    "rememberConsentGiven", "rememberConsentGivenForHours", "forgetConsentGiven", "disableCookies",
                    "enableDoNotTrack", "setDoNotTrack")
MTM_MODULE_KEYS = ("bundleTracker", "enableFormAnalytics", "enableMediaAnalytics", "enableLinkTracking",
                   "enableFileTracking", "enableHeartBeatTimer", "enableJSErrorTracking", "enableCrossDomainLinking",
                   "trackAllContentImpressions", "trackVisibleContentImpressions", "alwaysUseSendBeacon", "trackBots")
MTM_LOAD_TRIGGERS = ("PageView", "DomReady", "WindowLoaded")
MTM_CONSENT_CALL_RE = re.compile(r"""['"](setConsentGiven|rememberConsentGiven|forgetConsentGiven|requireConsent|"""
                                 r"""setCookieConsentGiven|rememberCookieConsentGiven|forgetCookieConsentGiven|"""
                                 r"""requireCookieConsent|forgetConsentGiven)['"]""")
MTM_PLAIN_OPS = {"equals", "equals_exactly", "contains", "starts_with", "ends_with"}


def _mtm_var_desc(v):
    """A variable as it is read: its interface name when the source keeps it, then what it reads."""
    if isinstance(v, dict) and "type" in v:
        t, p = v["type"], v.get("parameters") or {}
        if not isinstance(p, dict):
            p = {}
        if t == "DataLayer":
            base = "dataLayer:%s" % p.get("dataLayerName")
        elif t == "MatomoConfiguration":
            base = "MatomoConfig(url=%s, idSite=%s, requireConsent=%s, requireCookieConsent=%s)" % (
                p.get("matomoUrl"), p.get("idSite"), p.get("requireConsent"), p.get("requireCookieConsent"))
        elif t == "CustomJsFunction":
            base = "JS:" + short(p.get("jsFunction", ""), 70)
        elif t == "JavaScript":
            base = "JS:%s" % p.get("variableName")
        elif t == "Constant":
            base = "constant:%s" % p.get("constantValue")
        elif t == "Cookie":
            base = "cookie:%s" % p.get("cookieName")
        elif t == "DomElement":
            base = "DOM:%s%s" % (p.get("cssSelector") or p.get("elementId"),
                                 "@" + p["attributeName"] if p.get("attributeName") else "")
        elif t == "UrlParameter":
            base = "url.param:%s" % p.get("parameterName")
        else:
            base = t
        name = v.get("name")
        return "%s [%s]" % (name, base) if name and name != t else base
    return str(v)


def _mtm_render(v):
    if isinstance(v, dict):
        if "joinedVariable" in v:
            return "".join(x if isinstance(x, str) else "{{%s}}" % _mtm_var_desc(x) for x in v["joinedVariable"])
        if "type" in v and "parameters" in v:
            return "{{%s}}" % _mtm_var_desc(v)
        return {k: _mtm_render(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_mtm_render(x) for x in v]
    return v


def _mtm_tag_row(t, name, trig_view):
    p = _mtm_render(t.get("parameters", {}))
    typ = t.get("type")
    row = {"platform": "MTM", "id": str(t.get("id", t.get("idtag"))), "name": name, "type": typ,
           "params": {}, "firing": [], "blocking": [], "fire_limit": t.get("fireLimit", t.get("fire_limit")),
           "fire_delay": t.get("fireDelay", t.get("fire_delay")), "priority": t.get("priority"),
           "start_date": t.get("startDate", t.get("start_date")), "end_date": t.get("endDate", t.get("end_date"))}
    if typ == "Matomo":
        keep = ("matomoConfig", "trackingType", "eventCategory", "eventAction", "eventName", "eventValue", "idGoal",
                "customUrl", "documentTitle", "isEcommerceView", "customDimensions")
        row["params"] = {k: short(p.get(k), 200) for k in keep if p.get(k) not in (None, "", [], False)}
    elif typ == "CustomHtml":
        html = p.get("customHtml", "")
        row["params"] = {"htmlPosition": p.get("htmlPosition"), "html": html}  # kept whole
        row["hosts"] = hosts_in(str(html))
        calls = sorted(set(MTM_CONSENT_CALL_RE.findall(str(html))))
        if calls:
            add_signal(row, "consent_api", "drives Matomo consent: " + ", ".join(calls))
    else:
        row["params"] = {k: short(v, 200) for k, v in p.items()}
    merge_signals(row, scan_signals(leaves(t.get("parameters")) if typ != "Matomo" else
                                    leaves({k: v for k, v in (t.get("parameters") or {}).items() if k != "matomoConfig"})))
    row["firing"] = [trig_view(i) for i in t.get("fireTriggerIds", t.get("fire_trigger_ids", []))]
    row["blocking"] = [trig_view(i) for i in t.get("blockTriggerIds", t.get("block_trigger_ids", []))]
    return row


def _mtm_status(row, native_status):
    row["status"] = "active" if native_status in (None, "active") else "paused"
    if row.get("start_date") or row.get("end_date"):
        row["schedule"] = "%s -> %s" % (row.get("start_date"), row.get("end_date"))


def _mtm_var_key(v):
    """Identity of a variable whatever its name: type and settings (the client code's own variable list
    replaces each name by the type; the copies inside tags and triggers keep it)."""
    return json.dumps([v.get("type"), v.get("parameters"), v.get("lookUpTable", v.get("lookup_table")),
                       v.get("defaultValue", v.get("default_value"))], sort_keys=True, default=str)


def _mtm_inline_vars(d):
    """Variable objects copied into tags and triggers: {key: {"names": set, "users": set, "obj": first copy}}."""
    found = {}

    def walk(o, user):
        if isinstance(o, dict):
            if "type" in o and ("Variable" in o or "lookUpTable" in o):
                e = found.setdefault(_mtm_var_key(o), {"names": set(), "users": set(), "obj": o})
                if o.get("name") and o.get("name") != o.get("type"):
                    e["names"].add(o["name"])
                e["users"].add(user)
            for x in o.values():
                walk(x, user)
        elif isinstance(o, list):
            for x in o:
                walk(x, user)
    for t in d.get("tags", []):
        walk(t.get("parameters"), "tag %s" % t.get("id"))
    for t in d.get("triggers", []):
        walk(t.get("conditions"), "trigger %s" % t.get("id"))
        walk(t.get("parameters"), "trigger %s" % t.get("id"))
    return found


def _mtm_var_row(v, name, users):
    p = v.get("parameters") or {}
    params = {}
    if isinstance(p, dict):
        for k, x in p.items():
            if v.get("type") == "MatomoConfiguration":
                continue  # summarised in meta.matomo_configs
            params[k] = x if k == "jsFunction" else short(x, 300)  # the code of a JS variable is kept whole
    return {"name": name, "type": v.get("type"), "params": params,
            "lookup_table": v.get("lookUpTable", v.get("lookup_table")) or [],
            "default_value": v.get("defaultValue", v.get("default_value")), "used_by": sorted(users)}


def _mtm_config_summary(name, p, used_by, consent_tags):
    on = [k for k in MTM_MODULE_KEYS if _truthy(p.get(k))]
    consent = {k: p.get(k) for k in MTM_CONSENT_KEYS if k in p and p.get(k) not in ("", None)}
    required = [k for k in ("requireConsent", "requireCookieConsent", "requireConsentForRestrictedData")
                if _truthy(p.get(k))]
    if required:
        verdict = "consent required by the configuration (%s)" % ", ".join(required)
    elif consent_tags:
        verdict = "no consent required by the configuration; tag(s) %s call Matomo consent methods" % ", ".join(consent_tags)
    else:
        verdict = "no consent mechanism in the container* (the CMP may still hold the container: to confirm)"
    return {"name": name, "matomoUrl": p.get("matomoUrl"), "idSite": p.get("idSite"), "consent": consent,
            "consent_summary": verdict, "modules_on": on, "cookieDomain": p.get("cookieDomain") or None,
            "custom_dimensions": len(p.get("customDimensions") or []), "used_by": sorted(used_by),
            # older key names kept for compatibility
            "requireConsent": p.get("requireConsent"), "requireCookieConsent": p.get("requireCookieConsent"),
            "setConsentGiven": p.get("setConsentGiven")}


MTM_MODULE_SWITCH_RE = re.compile(r"(HeatmapSessionRecording|FormAnalytics|MediaAnalytics)(?:::|\.)(enable|disable)\b")


def _mtm_switch_checks(tags, other_texts=()):
    """A tracker module switched on by a tag and never switched off anywhere in the container: the tag holds
    nothing back unless the module is off by default (references/families.md, family 1)."""
    on, off = {}, set()
    for t in tags:
        for mod, act in MTM_MODULE_SWITCH_RE.findall(t.get("sig") or ""):
            if act == "enable":
                on.setdefault(mod, []).append(str(t["id"]))
            else:
                off.add(mod)
    for txt in other_texts:
        for mod, act in MTM_MODULE_SWITCH_RE.findall(txt or ""):
            if act == "disable":
                off.add(mod)
    return ["Matomo module switched on by tag(s) %s (%s::enable) and never switched off in the container (no "
            "%s::disable): the tag holds nothing back unless the instance turns the module off by default; "
            "references/families.md, family 1, 'Consent that only switches on'" % (", ".join(ids), mod, mod)
            for mod, ids in sorted(on.items()) if mod not in off]


def _mtm_checks(tags, triggers, variables, consent_note_tags=None):
    """Mechanical checks on a normalised MTM container.
    tags: [{id, type, status, fire, block, delay, sig}], triggers: {id: {type, conds: [(key, desc, comparison, expected)]}},
    variables: [{desc, type, used_by}]."""
    out = []
    used_trig = {}
    for t in tags:
        for k in ("fire", "block"):
            for tid in t[k]:
                used_trig.setdefault(tid, []).append(t["id"])
    for tid, tr in triggers.items():
        conds = tr["conds"]
        for key, desc, comp, exp in conds:
            base = str(comp or "")
            neg = base.startswith("not_")
            base = base[4:] if neg else base
            if base in MTM_PLAIN_OPS and isinstance(exp, str) and REGEX_LIKE_RE.search(exp):
                out.append("regex pattern under a plain-text comparison, %s: trigger %s (%s): "
                           "%s %s %s%s" % ("so the negated condition is always true" if neg else "never matches as intended",
                                           tid, tr["type"], desc, comp, exp,
                                           "; used by tags " + ", ".join(used_trig[tid]) if tid in used_trig else ""))
            in_path = re.match(r"PagePath\b", str(desc)) and isinstance(exp, str) and (
                (base in MTM_PLAIN_OPS and re.search(r"[?=&]", exp)) or
                (base in ("regexp", "regexp_ignore_case") and re.search(r"\\\?|\\=|[\w\]]=\w", exp)))
            if in_path:
                out.append("query string searched in the page path, which never holds it (use PageUrl): trigger %s: "
                           "%s %s %s" % (tid, desc, comp, exp))
        eq = {}
        for key, desc, comp, exp in conds:
            if comp in ("equals", "equals_exactly"):
                eq.setdefault(key, set()).add(str(exp).lower() if comp == "equals" else str(exp))
        for key, vals in eq.items():
            if len(vals) > 1:
                out.append("contradictory conditions, the trigger can never be met: trigger %s: %s equals %s at once"
                           % (tid, [d for k, d, c, e in conds if k == key][0], " and ".join(sorted(vals))))
        for key, desc, comp, exp in conds:  # equals X, and a pattern on the same variable that X does not meet
            if key not in eq or len(eq[key]) != 1 or not isinstance(exp, str):
                continue
            val = next(iter(eq[key]))
            ci = comp in ("regexp_ignore_case",) or comp in ("contains", "starts_with", "ends_with")
            v, e = (val.lower(), exp.lower()) if ci else (val, exp)
            try:
                ok = {"contains": lambda: e in v, "starts_with": lambda: v.startswith(e), "ends_with": lambda: v.endswith(e),
                      "regexp": lambda: re.search(exp, val, re.I) is not None,  # equals may be case-insensitive
                      "regexp_ignore_case": lambda: re.search(exp, val, re.I) is not None}.get(comp, lambda: True)()
            except re.error:
                ok = True
            if not ok:
                out.append("contradictory conditions, the trigger can never be met: trigger %s: %s equals %s and %s %s"
                           % (tid, desc, val, comp, exp))
        for key, desc, comp, exp in conds:
            if comp in ("not_equals", "not_equals_exactly") and key in eq and \
                    (str(exp).lower() if comp == "not_equals" else str(exp)) in eq[key]:
                out.append("contradictory conditions, the trigger can never be met: trigger %s: %s equals and does "
                           "not equal %s" % (tid, desc, exp))
    active = [t for t in tags if t["status"] == "active"]
    for t in active:
        both = sorted(set(t["fire"]) & set(t["block"]))
        if both:
            out.append("tag %s is blocked by its own firing trigger %s: it never fires" % (t["id"], ", ".join(map(str, both))))
        fire_types = [triggers.get(i, {}).get("type") for i in t["fire"]]
        blockers = [(i, triggers.get(i, {}).get("type")) for i in t["block"] if i not in t["fire"]]
        late = [(i, ty) for i, ty in blockers if ty not in MTM_LOAD_TRIGGERS]
        if not late or not fire_types:
            continue
        blk = ", ".join("%s (%s)" % b for b in late)
        if all(ty in MTM_LOAD_TRIGGERS for ty in fire_types):
            out.append("tag %s fires only at page load (%s) and is blocked by trigger(s) %s, which can only come "
                       "after: a blocker never undoes a tag already fired, so it never stops it on that page%s "
                       "(references/matomo_tag_manager.md section 8)"
                       % (t["id"], ", ".join(fire_types), blk,
                          " unless the fire delay (%s ms) outlasts it" % t["delay"] if t.get("delay") else ""))
        else:
            out.append("tag %s fires on repeatable events (%s) and is blocked by trigger(s) %s: after the blocker's "
                       "first match the tag stays blocked until the page is reloaded. A defect when the blocker excludes "
                       "one case (a link, an element, a value: the events that follow are lost; a condition on the "
                       "firing trigger is the fix), intended when it marks a state for the whole page (a consent "
                       "refusal) (references/matomo_tag_manager.md section 8)"
                       % (t["id"], ", ".join(x for x in fire_types if x not in MTM_LOAD_TRIGGERS), blk))
    seen = {}
    for t in active:
        k = (t["type"], t["sig"], tuple(sorted(t["fire"])))
        seen.setdefault(k, []).append(t["id"])
    for ids in seen.values():
        if len(ids) > 1:
            out.append("identical tags (same type, settings and firing triggers): %s, each event sent %d times"
                       % (", ".join(ids), len(ids)))
    pv = {}
    for t in active:
        if t["type"] == "Matomo" and t.get("tracking") == "pageview":
            for tid in t["fire"]:
                pv.setdefault((tid, t.get("dest")), []).append(t["id"])
    for (tid, dest), ids in pv.items():
        if len(ids) > 1 and len(set(ids)) > 1:
            out.append("several Matomo page view tags on trigger %s to the same site (%s): tags %s, page views counted "
                       "more than once" % (tid, dest, ", ".join(sorted(set(ids)))))
    unused_t = [str(i) for i in triggers if i not in used_trig]
    if unused_t:
        out.append("triggers used by no tag: %s" % ", ".join(unused_t))
    unused_v = [v["desc"] for v in variables if not v["used_by"] and v["type"] not in ("MatomoConfiguration",)]
    if unused_v:
        out.append("variables used by no tag or trigger: %s" % "; ".join(short(x, 90) for x in unused_v))
    return out


def _mtm_dest(p):
    cfg = (p or {}).get("matomoConfig")
    if isinstance(cfg, dict):
        cp = cfg.get("parameters") or {}
        return "%s idSite %s" % (cp.get("matomoUrl"), cp.get("idSite"))
    return str(cfg)


def mtm_client(text, include_infra):
    i = text.index("MatomoTagManager.addContainer(") + len("MatomoTagManager.addContainer(")
    d = json.loads(text[i:balanced_json(text, i)])
    trig = {t["id"]: t for t in d.get("triggers", [])}

    def cond_text(c):
        return "%s %s %s" % (_mtm_var_desc(c.get("actual")), c.get("comparison"), c.get("expected"))

    def trig_view(tid):
        t = trig.get(tid, {"type": "?", "parameters": {}, "conditions": []})
        return {"id": tid, "name": None, "type": t.get("type"), "params": t.get("parameters") or {},
                "conditions": [cond_text(c) for c in t.get("conditions", [])]}

    tags = []
    for t in d.get("tags", []):
        row = _mtm_tag_row(t, None, trig_view)
        row["name_md5"] = t.get("name")
        _mtm_status(row, "active")
        tags.append(row)
    inline = _mtm_inline_vars(d)
    custom = ("DataLayer", "CustomJsFunction", "JavaScript", "Constant", "Cookie", "DomElement", "UrlParameter",
              "MatomoConfiguration", "ReferrerUrl", "Url", "ClickHtmlAttribute")
    variables, unnamed = [], 0
    for v in d.get("variables", []):
        e = inline.get(_mtm_var_key(v), {"names": set(), "users": set()})
        name = " / ".join(sorted(e["names"])) or None
        if name is None and v.get("type") not in custom:
            name = v.get("type")  # a predefined variable is named by its type
        elif name is None and not e["users"]:
            unnamed += 1
        variables.append(_mtm_var_row(v, name, e["users"]))
    consent_tags = [r["id"] for r in tags if (r.get("signals") or {}).get("consent_api")]
    configs = []
    for v in d.get("variables", []):
        if v.get("type") == "MatomoConfiguration":
            e = inline.get(_mtm_var_key(v), {"names": set(), "users": set()})
            configs.append(_mtm_config_summary(" / ".join(sorted(e["names"])) or None, v.get("parameters") or {},
                                               e["users"], consent_tags))
    ntags = [{"id": r["id"], "type": r["type"], "status": "active", "fire": t.get("fireTriggerIds", []),
              "block": t.get("blockTriggerIds", []), "delay": t.get("fireDelay"),
              "sig": json.dumps(t.get("parameters"), sort_keys=True), "tracking": (t.get("parameters") or {}).get("trackingType"),
              "dest": _mtm_dest(t.get("parameters"))} for r, t in zip(tags, d.get("tags", []))]
    ntrig = {tid: {"type": t.get("type"),
                   "conds": [(_mtm_var_key(c["actual"]) if isinstance(c.get("actual"), dict) else str(c.get("actual")),
                              _mtm_var_desc(c.get("actual")), c.get("comparison"), c.get("expected"))
                             for c in t.get("conditions", [])]} for tid, t in trig.items()}
    nvars = [{"desc": _mtm_var_desc(v), "type": v.get("type"),
              "used_by": inline.get(_mtm_var_key(v), {"users": set()})["users"]} for v in d.get("variables", [])]
    checks = _mtm_checks(ntags, ntrig, nvars)
    checks += _mtm_switch_checks(ntags, [json.dumps(d.get("variables", []))])
    tviews = [trig_view(k) for k in trig]
    m = re.search(r"var ignoreGtmDataLayer = (\w+); var activelySyncGtmDataLayer = (\w+)", text[:2000])
    meta = {"container_id": d.get("id"), "idsite": d.get("idsite"), "version_name": d.get("versionName"),
            "revision": d.get("revision"), "environment": d.get("environment"), "tags_total": len(tags),
            "triggers": len(trig), "variables": len(d.get("variables", [])),
            "ignoreGtmDataLayer": m.group(1) if m else None,
            "activelySyncGtmDataLayer": m.group(2) if m else None,
            "matomo_configs": configs, "_variables": variables, "_checks": checks}
    notes = ["Client code: tag names are replaced by their MD5 hash (name_md5); triggers carry the name of their type. "
             "Variables keep their interface name in the tags and triggers that use them (the container's own variable "
             "list replaces it by the type): the 'variables' list of the view (--out) gives each variable with that name, "
             "what it reads (full code of JavaScript variables), its lookup table, default value and users. Tag, trigger "
             "IDs are identical to the interface.",
             "Only the published environment (%s) is visible: no drafts, no other versions." % d.get("environment"),
             "Paused tags are not in the published client code: confirm with an export."]
    if unnamed:
        notes.append("%d variable(s) without their interface name: used by no tag or trigger, so the client code "
                     "keeps only their type (listed in Checks)." % unnamed)
    return meta, tags, tviews, notes, d


def mtm_export(d, include_infra):
    trig = {t["idtrigger"]: t for t in d.get("triggers", [])}
    variables = {v["name"]: v for v in d.get("variables", [])}

    def cond_text(c):
        a = c.get("actual")
        v = variables.get(a)
        return "%s%s %s %s" % (a, " [%s]" % _mtm_var_desc(dict(v, name=None)) if v else "", c.get("comparison"),
                               c.get("expected"))

    def trig_view(tid):
        t = trig.get(tid, {"name": "?", "type": "?", "parameters": {}, "conditions": []})
        return {"id": tid, "name": t.get("name"), "type": t.get("type"), "params": t.get("parameters") or {},
                "conditions": [cond_text(c) for c in t.get("conditions", [])]}

    tags = []
    for t in d.get("tags", []):
        row = _mtm_tag_row(t, t.get("name"), trig_view)
        _mtm_status(row, t.get("status"))
        tags.append(row)
    users = {}
    ref_re = re.compile(r"\{\{([^{}]+)\}\}")
    for t in d.get("tags", []):
        for n in set(ref_re.findall(json.dumps(t.get("parameters"), ensure_ascii=False))):
            users.setdefault(n, set()).add("tag %s" % t.get("idtag"))
    for t in d.get("triggers", []):
        for c in t.get("conditions", []):
            users.setdefault(str(c.get("actual")), set()).add("trigger %s" % t.get("idtrigger"))
        for n in set(ref_re.findall(json.dumps(t.get("parameters"), ensure_ascii=False))):
            users.setdefault(n, set()).add("trigger %s" % t.get("idtrigger"))
    for v in d.get("variables", []):  # a variable may reference another one (lookup tables, settings)
        for n in set(ref_re.findall(json.dumps(v.get("parameters"), ensure_ascii=False))):
            users.setdefault(n, set()).add("variable %s" % v.get("name"))
    consent_tags = [r["id"] for r in tags if (r.get("signals") or {}).get("consent_api")]
    cfg = [v for v in d.get("variables", []) if v.get("type") == "MatomoConfiguration"]
    var_rows = []
    for v in d.get("variables", []):
        r = _mtm_var_row(v, v.get("name"), users.get(v.get("name"), set()))
        r["id"] = v.get("idvariable")
        var_rows.append(r)
    ntags = [{"id": str(t.get("idtag")), "type": t.get("type"), "status": r["status"], "fire": t.get("fire_trigger_ids", []),
              "block": t.get("block_trigger_ids", []), "delay": t.get("fire_delay"),
              "sig": json.dumps(t.get("parameters"), sort_keys=True), "tracking": (t.get("parameters") or {}).get("trackingType"),
              "dest": str((t.get("parameters") or {}).get("matomoConfig"))} for r, t in zip(tags, d.get("tags", []))]
    ntrig = {tid: {"type": t.get("type"),
                   "conds": [(str(c.get("actual")), (lambda a: "%s [%s]" % (a, variables[a]["type"]) if a in variables
                                                    else str(a))(c.get("actual")), c.get("comparison"), c.get("expected"))
                             for c in t.get("conditions", [])]} for tid, t in trig.items()}
    nvars = [{"desc": "%s [%s]" % (v.get("name"), v.get("type")), "type": v.get("type"),
              "used_by": users.get(v.get("name"), set())} for v in d.get("variables", [])]
    checks = _mtm_checks(ntags, ntrig, nvars)
    checks += _mtm_switch_checks(ntags, [json.dumps(d.get("variables", []))])
    meta = {"container_id": d.get("idcontainer"), "idsite": d.get("idsite"), "container_name": d.get("name"),
            "revision": d.get("revision"), "version": d.get("version"), "tags_total": len(tags),
            "triggers": len(trig), "variables": len(variables),
            "activelySyncGtmDataLayer": d.get("activelySyncGtmDataLayer"),
            "matomo_configs": [_mtm_config_summary(c["name"], c.get("parameters") or {},
                                                   users.get(c["name"], set()), consent_tags) for c in cfg],
            "_variables": var_rows, "_checks": checks}
    notes = ["Version export: names, status, schedule dates and trigger references are available.",
             "What each {{Variable}} reads is in the 'variables' list of the view (--out), with the tags and triggers "
             "that use it."]
    return meta, tags, [trig_view(k) for k in trig], notes, d


# ---------------------------------------------------------------- Tag Commander
def _tc_atoms(raw):
    """Splits an 'a&&b&&c' expression into interpreted atoms."""
    atoms = []
    for a in [x for x in raw.split("&&") if x.strip()]:
        a = a.strip()
        m = re.match(r'^-1(!?)=+document\.location\.toString\(\)\.toLowerCase\(\)\.indexOf\("(.*?)"\.toLowerCase\(\)\)$', a)
        if m:
            atoms.append({"k": "url_contains", "v": m.group(2), "neg": m.group(1) == ""})
            continue
        m = re.match(r'^"(.*?)"(!?)=+document\.location\.toString\(\)$', a)
        if m:
            atoms.append({"k": "url_equals", "v": m.group(1), "neg": m.group(2) == "!"})
            continue
        m = re.match(r'^tC\.internalvars\.tc_pathname\.toString\(\)\.toLowerCase\(\)\.match\(new RegExp\("(.*?)"\.replace', a)
        if m:
            atoms.append({"k": "path_regex", "v": m.group(1), "neg": False})
            continue
        m = re.match(r'^"(.*?)"(!?)=+(tc_vars\.\w+|tc_vars\["\w+"\]|tC\.internalvars\.\w+)$', a)
        if m:
            atoms.append({"k": "variable_equals", "var": m.group(3), "v": m.group(1), "neg": m.group(2) == "!"})
            continue
        atoms.append({"k": "raw", "v": a, "neg": False})
    return atoms


def _tc_atom_text(a, negate):
    neg = a["neg"] != negate
    k = a["k"]
    if k == "url_contains":
        return 'URL %s "%s"' % ("does not contain" if neg else "contains", a["v"])
    if k == "url_equals":
        return 'URL %s "%s"' % ("!=" if neg else "=", a["v"])
    if k == "path_regex":
        return "%spath ~ /%s/i" % ("NOT " if neg else "", a["v"])
    if k == "variable_equals":
        return '%s %s "%s"' % (a["var"], "!=" if neg else "=", a["v"])
    return "%s(%s)" % ("NOT " if neg else "", a["v"])


def explain_scope(raw, mode):
    """mode 'run_if_true': the tag runs when the expression is true;
    'run_if_false': compiled form 'expr||(tag)', the tag runs when the expression is false."""
    if not raw:
        return ""
    atoms = _tc_atoms(raw)
    if mode == "run_if_true":
        return " AND ".join(_tc_atom_text(a, False) for a in atoms)
    return " OR ".join(_tc_atom_text(a, True) for a in atoms)


def tc_client(text, include_infra):
    head = text[:800]

    def g(pat):
        m = re.search(pat, head)
        return m.group(1).strip() if m else None

    meta = {"generator": g(r"tagContainer Generator v([\d.]+)"), "generated": g(r"Generated:\s*([^\r\n]+)"),
            "container_version": g(r"Version\s*:\s*([\d.]+)"), "idtc": g(r"IDTC\s*:\s*(\d+)"), "ids": g(r"IDS\s*:\s*(\d+)")}

    # listener triggers (name and category are exposed in the code)
    trig = {}
    lis = list(re.finditer(
        r'executeListener(\d+)_\d+_\d+:function\(t\)\{window\.top\.postMessage\(\'TC\.EX\.TRIGGER\.FIRED:\{\\?"id\\?":(\d+),'
        r'\\?"name\\?":\\?"(.*?)\\?",\\?"idcat\\?":(\d+),\\?"cat\\?":\\?"(.*?)\\?"\}', text))
    for m in lis:
        trig[int(m.group(2))] = {"id": int(m.group(2)), "kind": "listener",
                                 "name": fix_mojibake(m.group(3).replace("\\'", "'")),
                                 "category": fix_mojibake(m.group(5))}
    # the name is in double quotes, or in single quotes when it contains a double quote
    launch_re = re.compile(r"""tC\.launchTag\((\d+),(?:"((?:[^"\\]|\\.)*)"|'((?:[^'\\]|\\.)*)'),"""
                           r"""(-?\d+),(\d+),(\d+),(\d+)\)""")

    def tag_name(m):
        raw_name = m.group(2) if m.group(2) is not None else m.group(3)
        return fix_mojibake(raw_name.replace("\\'", "'").replace('\\"', '"'))

    def scan(body):
        rows, prev = [], 0
        for m in launch_re.finditer(body):
            tid = m.group(1)
            pos = body.rfind("tC.executeTag%s_" % tid, 0, m.start())
            prefix = body[prev:pos] if pos >= 0 else ""
            prev = m.end()
            if "postMessage" in prefix:
                prefix = prefix.split('"*"),')[-1]
            # residue of the previous statement: ')' closing its conditional group, then ','
            prefix = re.sub(r"^[),\s]+", "", prefix).strip()
            raw, mode = "", ""
            if prefix.endswith("&&("):
                raw, mode = prefix[:-3], "run_if_true"
            elif prefix.endswith("||("):
                raw, mode = prefix[:-3], "run_if_false"
            elif prefix:
                raw, mode = prefix, "raw"
            scope = explain_scope(raw, mode) if mode in ("run_if_true", "run_if_false") else short(raw, 200)
            rows.append({"tag_id": int(tid), "name": tag_name(m),
                         "template_id": int(m.group(4)), "trigger_id": int(m.group(7)),
                         "scope_raw": raw, "scope_mode": mode,
                         # readable form repaired; scope_raw keeps the value exactly as compiled
                         "scope": fix_mojibake(scope), "scope_encoding_suspect": fix_mojibake(scope) != scope})
        return rows

    launches = []
    starts = [m.start() for m in lis]
    ev_pos = text.find("tC.event=tC.event||{}", starts[-1]) if starts else -1
    for n, s0 in enumerate(starts):
        e0 = starts[n + 1] if n + 1 < len(starts) else (ev_pos if ev_pos > 0 else s0 + 20000)
        launches.extend(scan(text[s0:e0]))
    handlers = list(re.finditer(r"tC\.event\.(\w+?)ListFunctions\.push\(\(function\(t,e\)\{", text))
    for n, m in enumerate(handlers):
        end = js_block_end(text, m.end())  # not the first "}))": a handler may contain nested callbacks
        if end < 0:
            end = text.find("}))", m.end())
        if n + 1 < len(handlers):  # never read into the next handler
            end = min(end, handlers[n + 1].start())
        for row in scan(text[m.end():end]):
            row["event"] = m.group(1)
            launches.append(row)
            trig.setdefault(row["trigger_id"], {"id": row["trigger_id"], "kind": "custom event",
                                               "name": None, "category": "tC.event.%s" % m.group(1)})

    # tag definitions (body of the executed code)
    defs, bodies = {}, {}
    dpos = [(int(m.group(1)), m.start()) for m in re.finditer(r"executeTag(\d+)_\d+_\d+:function\(el,p\)\{", text)]
    for n, (tid, p0) in enumerate(dpos):
        p1 = dpos[n + 1][1] if n + 1 < len(dpos) else len(text)
        defs[tid] = hosts_in(text[p0:p1])
        bodies[tid] = scan_signals(text[p0:p1])

    by_tag = {}
    for r in launches:
        by_tag.setdefault(r["tag_id"], []).append(r)
    tags = []
    for tid in sorted(defs):
        ls = by_tag.get(tid, [])
        tags.append({"platform": "Tag Commander", "id": str(tid), "name": ls[0]["name"] if ls else None,
                     "type": ("template %s" % ls[0]["template_id"]) if ls else None,
                     "status": "active" if ls else "defined but never launched in this file",
                     "hosts": defs[tid], "signals": bodies.get(tid, {}),
                     "launches": [{"trigger_id": r["trigger_id"],
                                   "trigger": (trig.get(r["trigger_id"], {}).get("name")
                                               or trig.get(r["trigger_id"], {}).get("category")),
                                   "trigger_kind": trig.get(r["trigger_id"], {}).get("kind"),
                                   "scope": r["scope"], "scope_raw": short(r["scope_raw"], 400),
                                   "scope_mode": r["scope_mode"],
                                   "scope_encoding_suspect": r["scope_encoding_suspect"]} for r in ls]})
    meta.update({"tags_defined": len(defs), "tags_launched": len(by_tag),
                 "listeners": len([t for t in trig.values() if t["kind"] == "listener"]),
                 "custom_event_triggers": len([t for t in trig.values() if t["kind"] != "listener"]),
                 "internal_vars": len(set(re.findall(r"initiators\.var(\d+)=function", text)))})
    notes = ["Client code: the scope is compiled into JS conditions placed in front of each tag; the URLs and variables "
             "tested are readable (field scope).",
             "Inverted form: 'expr||(tag)' means the tag runs when expr is FALSE (scope_mode = run_if_false). "
             "The scope field is already turned the right way round (De Morgan).",
             "Per-tag consent categories are NOT visible in this file: they belong to the separate privacy module "
             "(tC.privacy, TC_PRIVACY cookie). Treat consent as not determinable from the client code alone*.",
             "Tag names and listener trigger names are the ones typed in the interface; custom-event triggers have no "
             "name in the code (identified by the tC.event.<name> event).",
             "A text containing 'Ã©' is UTF-8 read twice: repaired automatically at extraction."]
    suspect = sorted({r["tag_id"] for r in launches if r["scope_encoding_suspect"]})
    if suspect:
        notes.append("Scope values wrongly encoded (e.g. 'Ã©' for 'é') on tags %s: shown repaired in scope, kept as "
                     "compiled in scope_raw. If the served file really holds this value, the condition may never "
                     "match the site's variable: check on the live site, or whether the file was re-encoded when saved."
                     % ", ".join(str(x) for x in suspect))
    tviews = sorted(trig.values(), key=lambda x: x["id"])
    return meta, tags, tviews, notes, {"launches": launches, "defs": {str(k): v for k, v in defs.items()}}


# ---------------------------------------------------------------------- output
def cut(s, n):
    return s if len(s) <= n else s[: n - 1] + "…(cut, see --out)"


def one_line(t):
    def cond(c):
        if isinstance(c, dict) and "if" in c:
            s = " & ".join(c["if"])
            if c.get("unless"):
                s += " UNLESS " + " | ".join(c["unless"])
            return s
        if isinstance(c, dict):
            ev = (c.get("params") or {}).get("eventName") if isinstance(c.get("params"), dict) else None
            return "%s#%s%s %s" % (c.get("name") or c.get("type"), c.get("id"), " [event=%s]" % ev if ev else "",
                                   " & ".join(c.get("conditions", [])))
        return str(c)
    if t["platform"] == "Tag Commander":
        ls = t.get("launches", [])
        return "%s | %s | %s | %s | %s" % (t["id"], t.get("name"), t.get("type"),
                                          cut("; ".join(sorted({str(l["trigger"]) for l in ls})), 70),
                                          cut("; ".join(sorted({l["scope"] for l in ls if l["scope"]})), 110))
    return "%s | %s | %s | F: %s | B: %s" % (t["id"], t.get("name") or t.get("name_md5") or "-", t.get("type"),
                                            cut(" || ".join(cond(c) for c in t.get("firing", [])), 220),
                                            cut(" || ".join(cond(c) for c in t.get("blocking", [])), 110))


# Secrets (access tokens of conversion APIs, API keys) sit in clear in containers, mostly in constant
# variables of server containers. The view and the raw file are kept and shared: mask them by default.
SECRET_NAME_RE = re.compile(r"token|secret|api[\s_-]?key|access[\s_-]?key|passw(or)?d|oauth|bearer|"
                            r"private[\s_-]?key|credential", re.I)
_CONST_REF_RE = re.compile(r"^\{\{constant:([^{}]+)\}\}$")


def _secret_value(v):
    """A literal value long enough to be a secret, not a reference or a sentence."""
    if not isinstance(v, str):
        return None
    m = _CONST_REF_RE.match(v.strip())
    v = m.group(1) if m else v.strip()
    if len(v) < 12 or " " in v or v.startswith("{{"):
        return None
    return v


def find_secrets(view):
    """Values to mask: constants whose name says secret, and secret-named fields of tags. Returns {value: label}."""
    found = {}
    for var in view.get("variables") or []:
        name = str(var.get("name") or "")
        params = var.get("params") or {}
        if SECRET_NAME_RE.search(name):
            for v in (params.get("value"), params.get("constantValue")):
                s = _secret_value(v)
                if s:
                    found.setdefault(s, "variable " + name)

    def walk(o, key, where):
        if isinstance(o, dict):
            for k, x in o.items():
                walk(x, k, where)
        elif isinstance(o, list):
            for x in o:
                walk(x, key, where)
        elif key and SECRET_NAME_RE.search(str(key)):
            s = _secret_value(o)
            if s:
                found.setdefault(s, "%s, field %s" % (where, key))
    for t in view.get("tags") or []:
        where = "tag %s" % t.get("id")
        walk(t.get("params"), None, where)
        walk(t.get("event_parameters"), None, where)
    return found


def mask_text(text, secrets):
    """Replaces each secret (as written in JSON or plain text) by a mask that keeps its length."""
    for s in sorted(secrets, key=len, reverse=True):
        mask = "[secret masked: %d chars]" % len(s)
        text = text.replace(json.dumps(s, ensure_ascii=False)[1:-1], mask).replace(s, mask)
    return text


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("--out")
    ap.add_argument("--raw")
    ap.add_argument("--table", action="store_true")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--keep-secrets", action="store_true",
                    help="keep access tokens and API keys in clear in the view and the raw file (masked by default)")
    a = ap.parse_args()

    text = read_text(a.file)
    kind, parsed = detect(text)
    if not kind:
        sys.exit("Format not recognised. Expected: gtm.js, GTM export (JSON), MTM container code, MTM export (JSON) or "
                 "Tag Commander container code. For a Tag Commander interface export, see references/tag_commander.md. "
                 "If the file was truncated (unbalanced braces), ask for the complete file as an attachment.")
    plat, src = kind
    fn = {("GTM", "client code"): gtm_client, ("MTM", "client code"): mtm_client,
          ("Tag Commander", "client code"): tc_client}.get(kind)
    try:
        if fn:
            meta, tags, trigs, notes, raw = fn(text, a.all)
        elif kind == ("GTM", "interface export"):
            meta, tags, trigs, notes, raw = gtm_export(parsed, a.all)
        else:
            meta, tags, trigs, notes, raw = mtm_export(parsed, a.all)
    except (ValueError, KeyError, IndexError, TypeError) as e:
        sys.exit("Recognised as %s (%s) but could not be read: %s. The file is probably truncated or incomplete: "
                 "ask for the complete file as an attachment." % (plat, src, e))

    if kind == ("GTM", "client code"):  # conditions that are also true while a dataLayer variable is unset
        try:
            res = raw.get("resource", raw) if isinstance(raw, dict) else {}
            macros, preds = res.get("macros", []), res.get("predicates", [])
            unless_idx = set()
            for rule in res.get("rules", []):
                blocking = any(part and part[0] == "block" for part in rule)
                for part in rule:
                    if part and part[0] == "unless" and blocking:
                        unless_idx.update(part[1:])
            loose, loose_block = [], []
            for i_pr, pr in enumerate(preds):
                a0, a1 = pr.get("arg0"), pr.get("arg1")
                if isinstance(a0, list) and len(a0) == 2 and a0[0] == "macro" and a0[1] < len(macros):
                    m = macros[a0[1]]
                    if m.get("function") in ("__v", "__d") and not m.get("vtp_setDefaultValue") and (
                            (pr.get("function") == "_re" and str(a1) in (".+", ".*", "^.+$", ".")) or
                            (pr.get("function") == "_eq" and pr.get("negate") and a1 == "")):
                        what = ("dataLayer %s" % m.get("vtp_name") if m["function"] == "__v" else
                                "page element %s (absent element or attribute)" % _gtm_macro_desc(m, macros))
                        txt = "%s %s %r" % (what, "matches" if pr["function"] == "_re" else "does not equal", a1)
                        (loose_block if i_pr in unless_idx else loose).append(txt)
            if loose_block:
                notes.append("Blocker exceptions also TRUE while the variable is unset (GTM compares it as the text 'undefined'), "
                             "so the blocker lets the tag through before the variable is set, or if the CMP / utility tag that "
                             "sets it never runs: %s. Likely a defect (SKILL.md, Step 6, family 4)." % "; ".join(sorted(set(loose_block))))
            if loose:
                notes.append("Firing conditions also TRUE while the variable is unset: %s. Usually harmless when the event that "
                             "triggers them is the one that sets the variable; check it (references/gtm.md, Unset variables)."
                             % "; ".join(sorted(set(loose))))
        except Exception:
            pass
    if kind == ("GTM", "client code") and not meta.get("container_public_id"):
        # the client code carries no ID of its own in its data: take it from the file name (gtm-GTM-XXXXXXX.js) or
        # from the code outside the data, when a single one appears there; the view says where it came from
        i_data = text.find("var data =")
        end = balanced_json(text, text.find("{", i_data)) if i_data >= 0 else 0
        outside = sorted(set(re.findall(r"\bGTM-[A-Z0-9]{4,10}\b", text[:max(i_data, 0)] + text[end:])))
        named = re.findall(r"GTM-[A-Z0-9]{4,10}", os.path.basename(a.file))
        if named:
            meta["container_public_id"], meta["container_public_id_from"] = named[0], "file name"
        elif len(outside) == 1:
            meta["container_public_id"], meta["container_public_id_from"] = outside[0], "code outside the data"
    # fingerprint of the source file: tells whether a container changed without depending on this script's version
    # (a later script renders the same container differently); the file name is kept, not its path
    with open(a.file, "rb") as fsrc:
        meta["source_sha256"] = hashlib.sha256(fsrc.read()).hexdigest()
    meta["source_file"] = os.path.basename(a.file)
    old_didomi = sorted(set(re.findall(r"didomiVendors(?:Raw)?Consent(?:Unknown|Denied)?", text)))
    if old_didomi:
        notes.append("Didomi: the container reads %s, the deprecated format with prefixed vendor IDs (iab:, didomi:, c:) "
                     "that change with the regulation applied to the visitor. Flag 'obsolete configuration (old variable), "
                     "to check' and see SKILL.md, Step 6, family 1, and references/families.md (Didomi: obsolete variable)." % ", ".join(old_didomi))
    variables = meta.pop("_variables", [])
    server_side = meta.pop("_server_side", [])
    checks = meta.pop("_checks", None)  # None: no mechanical check written for this platform yet
    settings = meta.pop("_settings", None)
    clients, transformations = meta.pop("_clients", None), meta.pop("_transformations", None)
    view = {"platform": plat, "source": src, "meta": meta, "notes": notes, "tags": tags, "triggers": trigs,
            "variables": variables, "server_side": server_side, "checks": checks}
    if clients or transformations:
        view["clients"], view["transformations"] = clients or [], transformations or []
    if settings is not None:
        view["google_tag_settings"] = settings
        dests = [t for t in tags if t.get("destination")]
        scope_container_settings(settings, tags, dests, notes)
        if dests:
            notes.append("Destination tags (%s): they do the conversion linking, so a paused or absent Conversion "
                         "Linker is not a gap." % ", ".join("%s %s" % (t["id"], t["destination"]["destination_id"])
                                                            for t in dests))
            for t in tags:
                if t["type"] in ("gclidw", "__gclidw") and t.get("status") == "paused" and \
                        _truthy(t["params"].get("enableUrlPassthrough")):
                    notes.append("The paused Conversion Linker %s had URL passthrough on, and no Google tag setting of "
                                 "this container sets it: URL passthrough is probably lost (to confirm in the "
                                 "interface, or set by the CMP)." % t["id"])
    secrets = find_secrets(view)
    if secrets:
        labels = sorted(set(secrets.values()))
        if a.keep_secrets:
            notes.append("%d secret value(s) (access tokens, API keys) kept in clear on request (--keep-secrets): %s. "
                         "Never copy them into the workbook or a shared file." % (len(secrets), "; ".join(labels)))
        else:
            notes.append("%d secret value(s) (access tokens, API keys) masked in this output and in --raw: %s. "
                         "Report that the container holds them in clear (a finding to watch), never their value; "
                         "--keep-secrets shows them." % (len(secrets), "; ".join(labels)))
            view = json.loads(mask_text(json.dumps(view, ensure_ascii=False), secrets))
            tags, meta, notes = view["tags"], view["meta"], view["notes"]
            server_side, checks = view["server_side"], view["checks"]
            clients, transformations = view.get("clients"), view.get("transformations")
            settings = view.get("google_tag_settings", settings)
            raw = json.loads(mask_text(json.dumps(raw, ensure_ascii=False), secrets))
    print("Platform : %s | Source : %s" % (plat, src))
    print("Meta     :", json.dumps(meta, ensure_ascii=False)[:600])
    for n in notes:
        print("Note     :", n)
    print("Tags     : %d in the view | Triggers: %d" % (len(tags), len(trigs)))
    consent_vars = variable_consent_settings(view.get("variables") or [])
    for cat, title in (("server_side", "Server   "), ("user_data", "User data"), ("consent_api", "Consent  ")):
        ids = [t["id"] for t in tags if (t.get("signals") or {}).get(cat)]
        line = ("tags " + ", ".join(ids)) if ids else "no signal in the tags"
        if cat == "consent_api" and consent_vars:
            line += "; variables with consent settings: " + "; ".join(consent_vars)
        print("%s: %s" % (title, line))
    for c in meta.get("matomo_configs") or []:  # MTM: consent is read in the Matomo configuration variable
        print("Matomo   : %s -> %s idSite %s | %s | modules on: %s | used by %s" % (
            c.get("name") or "(unnamed)", c.get("matomoUrl"), c.get("idSite"), c.get("consent_summary"),
            ", ".join(c.get("modules_on") or []) or "none", ", ".join(c.get("used_by") or []) or "nothing"))
    for c in clients or []:
        print("Client   : %s#%s (%s, %s): %s" % (c["name"], c["id"], c["type"], c["kind"], c["summary"]))
    for x in transformations or []:
        print("Transfo. : %s#%s (%s): %s" % (x["name"], x["id"], x["type"], x["summary"]))
    print("Checks   : %s" % ("not available for %s yet" % plat if checks is None else
                               "%d to look at" % len(checks) if checks else "nothing found"))
    for c in checks or []:
        print("Check    :", c)
    if settings is not None and "SERVER" in (meta.get("usage_context") or []):
        print("Gtag set.: not applicable (server container: Google tag settings live in the web container)")
    elif settings is not None:
        shown = [x for x in settings if x["label"] != "processing step"]
        print("Gtag set.: %s" % ("%d settings" % len(shown) if shown else
                                 "none (container without Google tag settings: not migrated to destination tags)"))
        for x in shown:
            where = (" " + x["destination"] if x["destination"] else
                     " container-wide" if x.get("applies_to") is not None else "")
            print("Setting  : %s [%s %s%s]: %s" % (x["label"], x["type"], x["id"], where, x["summary"]))
    for e in server_side:
        print("Endpoint : %s <- declared by tag(s) %s, %d hit type(s) mapped (detail in --out, key server_side)"
              % (e["endpoint"], ", ".join(e["declared_by"]) or "-", len(e["hits"])))
    if a.table:
        print("-" * 60)
        for t in tags:
            print(one_line(t))
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(view, f, ensure_ascii=False, indent=1)
        print("View written ->", a.out)
    if a.raw:
        with open(a.raw, "w", encoding="utf-8") as f:
            json.dump(raw, f, ensure_ascii=False)
        print("Raw written  ->", a.raw)


if __name__ == "__main__":
    main()
