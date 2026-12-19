#!/usr/bin/env python3
"""Compare the Content-Security-Policy of a site's pages with what a container needs.

Usage:
    python check_csp.py --view view.json --page URL HEADERS_FILE [HTML_FILE] [--page ...]
                        [--google-tld fr] [--out csp.json]

  view.json     the view written by extract_container.py --all --out (client code or export)
  URL           the page whose response was saved (its origin is what 'self' means)
  HEADERS_FILE  the response headers as saved by `curl -sSI URL` (or `curl -sSD - -o page.html URL`)
  HTML_FILE     optional: the page HTML, read for a <meta http-equiv="Content-Security-Policy">
  --google-tld  the country domain(s) of the audience, e.g. fr or fr,be: Google Ads and GA4 call
                www.google.<TLD>, which a policy must list one TLD at a time

The script does no network call: fetch the pages yourself and pass the files. It does not judge: it
lists, per page and per product, what the policy does not allow, with the source of each requirement.
What it reports is "to confirm" until the live check shows the violations in the console.

Requirements come from the vendors' own CSP documentation (references/csp.md, with links and dates);
for a vendor without one, only the hosts read in the container's code are checked.
"""
import argparse, json, re, sys
from urllib.parse import urlsplit

# --- requirements from official documentation (see references/csp.md for the sources) -------------
GOOGLE_DOC = "Google tag platform CSP guide (checked 2026-12-17)"
GA4 = {"img-src": ["https://www.googletagmanager.com", "https://*.google-analytics.com"],
       "connect-src": ["https://www.googletagmanager.com", "https://*.google-analytics.com", "https://*.google.com"]}
ADS = {"script-src-elem": ["https://www.googletagmanager.com", "https://www.googleadservices.com", "https://www.google.com"],
       "img-src": ["https://www.googletagmanager.com", "https://www.googleadservices.com", "https://googleads.g.doubleclick.net",
                   "https://pagead2.googlesyndication.com", "https://www.google.com", "https://www.google.<TLD>"],
       "connect-src": ["https://www.googletagmanager.com", "https://www.googleadservices.com", "https://googleads.g.doubleclick.net",
                       "https://pagead2.googlesyndication.com", "https://www.google.com", "https://www.google.<TLD>",
                       "https://ad.doubleclick.net"],
       "frame-src": ["https://www.googletagmanager.com"]}
FLOODLIGHT = {"img-src": ["https://www.googletagmanager.com", "https://ad.doubleclick.net", "https://ade.googlesyndication.com",
                          "https://adservice.google.com"],
              "connect-src": ["https://pagead2.googlesyndication.com", "https://www.google.com", "https://www.googleadservices.com",
                              "https://ad.doubleclick.net"],
              "frame-src": ["https://www.googletagmanager.com"]}
CLARITY = {d: ["https://*.clarity.ms", "https://c.bing.com"] for d in ("script-src-elem", "connect-src", "img-src")}
LINKEDIN = {"script-src-elem": ["https://snap.licdn.com"], "img-src": ["https://px.ads.linkedin.com"],
            "connect-src": ["https://px.ads.linkedin.com"]}
DOCS = {"Google Analytics 4": GOOGLE_DOC, "Google Ads": GOOGLE_DOC, "Floodlight": GOOGLE_DOC,
        "Microsoft Clarity": "Microsoft Clarity CSP page (checked 2026-12-17)",
        "LinkedIn Insight Tag": "LinkedIn Insight Tag troubleshooting page, domains not to block (checked 2026-12-17)"}
# vendors recognised in the code but with no official CSP list: only the hosts read in the code are checked
# tarteaucitron services that load a Google product (the CMP injects gtag.js itself)
TAC_GA4 = {"gtag", "gajs", "analytics", "gtagUa"}
TAC_ADS = {"googleads", "adwordsconversion", "adwordsremarketing", "googleadwordsconversion"}
NO_DOC = {"connect.facebook.net": "Meta Pixel", "facebook.com/tr": "Meta Pixel", "bat.bing.com": "Microsoft Advertising UET",
          "analytics.tiktok.com": "TikTok Pixel"}

FALLBACK = {"script-src-elem": ["script-src-elem", "script-src", "default-src"],
            "script-src": ["script-src", "default-src"],
            "img-src": ["img-src", "default-src"], "connect-src": ["connect-src", "default-src"],
            "frame-src": ["frame-src", "child-src", "default-src"]}
URL_RE = re.compile(r"""(?:https?:)?//[a-z0-9.-]+\.[a-z]{2,}(?::\d+)?[^\s"'<>()\\]*""", re.I)


# --- parsing --------------------------------------------------------------------------------------
def parse_policy(text):
    dirs = {}
    for part in text.split(";"):
        tok = part.strip().split()
        if tok and tok[0].lower() not in dirs:          # a repeated directive is ignored by browsers
            dirs[tok[0].lower()] = tok[1:]
    return dirs


def read_policies(headers_text, html_text=None):
    """Every policy of the page: enforced or report-only, from a header or a <meta> tag. Several policies
    are all applied: a request must pass each enforced one."""
    out = []
    block = headers_text.replace("\r", "")
    # keep the last response when curl followed redirects (-L): it starts at the last HTTP status line
    starts = [m.start() for m in re.finditer(r"(?im)^HTTP/[\d.]+ \d{3}", block)]
    if starts:
        block = block[starts[-1]:]
    for m in re.finditer(r"(?im)^(content-security-policy(?:-report-only)?)\s*:\s*(.+)$", block):
        kind = "report-only" if m.group(1).lower().endswith("only") else "enforced"
        for one in m.group(2).split(","):               # several policies in one header are comma-separated
            if one.strip():
                out.append({"kind": kind, "from": "header", "text": one.strip(), "directives": parse_policy(one)})
    if html_text:
        for m in re.finditer(r"""<meta[^>]+http-equiv\s*=\s*["']?content-security-policy["']?[^>]*>""", html_text, re.I):
            c = re.search(r"""content\s*=\s*("([^"]*)"|'([^']*)')""", m.group(0), re.I)
            if c:
                t = c.group(2) or c.group(3) or ""
                d = parse_policy(t)
                d.pop("frame-ancestors", None); d.pop("report-uri", None); d.pop("sandbox", None)  # ignored in <meta>
                out.append({"kind": "enforced", "from": "meta", "text": t, "directives": d})
    return out


def page_not_read(headers_text, html_text=None):
    """None when the saved response is the page itself; otherwise why it is not (an error status, a bot
    protection challenge): its headers are those of the error page, so nothing can be said of the policy."""
    block = headers_text.replace("\r", "")
    statuses = re.findall(r"(?im)^HTTP/[\d.]+ (\d{3})", block)
    if not statuses:
        return None
    code = int(statuses[-1])
    last = block[[m.start() for m in re.finditer(r"(?im)^HTTP/[\d.]+ \d{3}", block)][-1]:]
    challenge = re.search(r"(?im)^cf-mitigated\s*:\s*challenge", last) or (
        html_text and re.search(r"Attention Required!|challenge-platform|Just a moment\.\.\.", html_text) and code >= 400)
    if 200 <= code < 300 and not challenge:
        return None
    why = "bot protection challenge" if challenge else "HTTP %d" % code
    if challenge and code:
        why += " (HTTP %d)" % code
    return ("page not read: %s; the headers are those of that response, not of the page, so nothing is concluded "
            "about its policy (read the page in a browser, then pass its headers)" % why)


# --- matching (CSP level 3 source expressions) ----------------------------------------------------
def _host_match(pattern, host):
    if pattern == "*":
        return True
    if pattern.startswith("*."):
        return host.endswith(pattern[1:]) and host != pattern[2:]   # *.x.com does not cover x.com
    return host == pattern


def source_matches(src, url, page):
    """True when the source expression `src` allows `url` on the page `page` (both split URLs)."""
    s = src.strip()
    low = s.lower()
    if low == "'self'":
        return (url.scheme, url.hostname, url.port) == (page.scheme, page.hostname, page.port) or \
            (page.scheme == "http" and url.scheme == "https" and url.hostname == page.hostname)
    if low.startswith("'"):
        return False                                     # keywords, nonces and hashes do not allow a URL
    if re.fullmatch(r"[a-z][a-z0-9+.-]*:", low):         # scheme source, e.g. https:
        return url.scheme == low[:-1] or (low == "http:" and url.scheme == "https")
    if low == "*":
        return url.scheme in ("http", "https", "ws", "wss")
    m = re.fullmatch(r"(?:([a-z][a-z0-9+.-]*)://)?(\*|\*\.[^/:]+|[^/:*]+)(?::(\d+|\*))?(/.*)?", low)
    if not m:
        return False
    scheme, host, port, path = m.groups()
    if scheme:
        if not (url.scheme == scheme or (scheme == "http" and url.scheme == "https")):
            return False
    elif not (url.scheme == page.scheme or (page.scheme == "http" and url.scheme == "https")):
        return False
    if not _host_match(host, (url.hostname or "").lower()):
        return False
    if port and port != "*":
        default = {"http": 80, "https": 443}.get(url.scheme)
        if int(port) != (url.port or default):
            return False
    if path and path != "/":
        p = url.path or "/"
        if path.endswith("/") and not p.startswith(path):
            return False
        if not path.endswith("/") and p != path:
            return False
    return True


def effective(dirs, directive):
    for d in FALLBACK.get(directive, [directive]):
        if d in dirs:
            return d, dirs[d]
    return None, None                                    # no directive and no default-src: allowed


def url_allowed(policy, directive, url, page):
    name, sources = effective(policy["directives"], directive)
    if sources is None:
        return True, None
    low = [x.lower() for x in sources]
    if directive.startswith("script") and ("'strict-dynamic'" in low or any(x.startswith("'nonce-") for x in low)):
        # scripts GTM injects (templates, external scripts of custom HTML tags) carry the page's nonce, and
        # 'strict-dynamic' trusts them: hosts do not decide (tested 2026-12-17, references/csp.md)
        return None, name
    return any(source_matches(x, url, page) for x in sources), name


def script_traits(policy):
    name, sources = effective(policy["directives"], "script-src-elem")
    if sources is None:
        return {"restricted": False}
    low = [x.lower() for x in sources]
    nonce = any(x.startswith("'nonce-") for x in low)
    hashed = any(re.match(r"'sha(256|384|512)-", x) for x in low)
    strict = "'strict-dynamic'" in low
    # with a nonce or a hash, browsers ignore 'unsafe-inline'; with 'strict-dynamic', hosts are ignored too
    inline = strict or ("'unsafe-inline'" in low and not nonce and not hashed)
    _, ev = effective(policy["directives"], "script-src")
    unsafe_eval = ev is None or "'unsafe-eval'" in [x.lower() for x in ev]
    return {"restricted": True, "directive": name, "nonce": nonce, "hash": hashed, "strict_dynamic": strict,
            "inline_allowed": inline, "eval_allowed": unsafe_eval}


# --- what the container needs ---------------------------------------------------------------------
def _type(t):
    ty = str(t.get("type") or "").lstrip("_")
    return "html" if ty == "CustomHtml" else ty      # an MTM custom HTML tag is read like a GTM one


def _text(t):
    return json.dumps([t.get("params"), t.get("permissions")], ensure_ascii=False)


def needs(view, google_tld):
    """Products with their official requirements, and hosts read in the code, each with its tags."""
    products, code_hosts, notes = {}, {}, []
    def add(product, req, tag):
        tags = products.setdefault(product, {"requirements": req, "tags": []})["tags"]
        if tag not in tags:
            tags.append(tag)
    active = [t for t in view.get("tags", []) if not t.get("infrastructure")
              and str(t.get("status") or "active").lower().startswith("activ")]
    for t in active:
        ty, txt, tid = _type(t), _text(t), str(t.get("id"))
        ids = re.findall(r"\b(G-[A-Z0-9]{4,}|AW-\d+|DC-\d+)\b", txt)
        ids += re.findall(r"\b((?:G|AW|DC)-)\{\{", txt)         # an ID built from a variable: AW-{{constant}}
        tac = set(re.findall(r"""tarteaucitron\.job\b[^;]{0,60}?\.push\(\s*\\?["'](\w+)""", txt))
        if tac:                                                   # the CMP loads these vendors itself
            if tac & TAC_GA4 and any(i.startswith("G-") for i in ids):
                add("Google Analytics 4", GA4, tid)
            if tac & TAC_ADS:
                add("Google Ads", ADS, tid)
            for svc in sorted(tac - TAC_GA4 - TAC_ADS - {"googletagmanager"}):
                note = "service %r loaded by tarteaucitron from tag %s: only the hosts read in the code are checked" % (svc, tid)
                if not any(n["note"] == note for n in notes):
                    notes.append({"vendor": "tarteaucitron", "note": note})
        if ty in ("gaawe", "gaawc", "ga4", "gaawe_ns") or (ty in ("googtag", "gtag") and any(i.startswith("G-") for i in ids)):
            add("Google Analytics 4", GA4, tid)
        if ty in ("awct", "sp", "gclidw", "awud", "awec", "awcc", "dest_aw", "ads") or \
                (ty in ("googtag", "gtag") and any(i.startswith("AW-") for i in ids)):
            add("Google Ads", ADS, tid)
        if ty in ("flc", "fls") or any(i.startswith("DC-") for i in ids):
            add("Floodlight", FLOODLIGHT, tid)
        if "clarity.ms" in txt:
            add("Microsoft Clarity", CLARITY, tid)
        if "snap.licdn.com" in txt or ty == "bzi":
            add("LinkedIn Insight Tag", LINKEDIN, tid)
        # Matomo: the host of its tracker (self-hosted or cloud), read in the code
        cand = URL_RE.findall(txt)
        if re.search(r"(matomo|piwik)\.(js|php)", txt, re.I):     # the usual snippet: var u="//host/"; u+"matomo.php"
            cand += [x + "matomo.php" for x in re.findall(r"""\bu\s*=\s*\\?["']((?:https?:)?//[^"'\\]+)""", txt)]
        for u in cand:
            # only a tracker address: matomo.js/php, piwik.js/php, an MTM container or a Matomo Cloud host
            # (a link to matomo.org documentation in a consent script is not a destination)
            if re.search(r"(matomo|piwik)\.(js|php)|/container_\w+\.js|\.matomo\.cloud", u, re.I):
                h = urlsplit(_norm(u)).hostname
                if h and h != "matomo.org" and not h.startswith("cdn.matomo"):
                    add("Matomo (%s)" % h, {d: ["https://" + h] for d in ("script-src-elem", "img-src", "connect-src")}, tid)
                    DOCS["Matomo (%s)" % h] = "Matomo CSP FAQ (checked 2026-12-17)"
        for key, vendor in NO_DOC.items():
            if key in txt and not any(n["vendor"] == vendor for n in notes):
                notes.append({"vendor": vendor, "note": "no official CSP documentation: only the hosts read in the code are checked; "
                              "the live check shows what else is blocked"})
        # hosts read in the code of custom HTML tags and templates
        perms = (t.get("permissions") or {}).get("inject_script") or []
        built = [u for u in perms if "*" in urlsplit(_norm(u)).netloc or not urlsplit(_norm(u)).hostname]
        if ty == "html":
            h = json.dumps(t.get("params"), ensure_ascii=False)
            # .src = x + '...' where x is not assigned a literal address in the tag (the Matomo snippet's
            # var u="https://host/" is read above), or a src made of a GTM variable
            unresolved = [v for v in re.findall(r"""\.src\s*=\s*([A-Za-z_$][\w$.]*)""", h)
                          if not re.search(r"\b%s\s*=\s*\\?[\"']((?:https?:)?//)" % re.escape(v.split(".")[0]), h)]
            # the usual snippets pass the address as an argument of their wrapper ((function(f,b,e,v){...})(...,
            # 'https://connect.facebook.net/...')): with any literal address in the tag, the host is there to read
            if (unresolved and not URL_RE.search(h)) or re.search(r"""src\s*=\s*\\?["']\{\{""", h):
                built.append("a script address built in the code")
        if built:
            notes.append({"vendor": "tag " + tid, "note": "loads a script whose address is only known at run time (%s): not "
                          "checked; the live check shows the host" % ", ".join(built[:3])})
        for u in perms:
            code_hosts.setdefault(("script-src-elem", _norm(u)), set()).add(tid)
        if ty in ("html",):
            html = json.dumps(t.get("params"), ensure_ascii=False)
            # <noscript> content never loads when JavaScript runs (which a GTM tag implies)
            html = re.sub(r"<noscript\b.*?</noscript>", "", html, flags=re.I | re.S)
            literal = r"""(?:data-gtmsrc|src)\s*=\s*\\?["']((?:https?:)?//[^"'\\]+)"""
            for el, directive in (("script", "script-src-elem"), ("img", "img-src"), ("iframe", "frame-src")):
                for attrs in re.findall(r"<%s\b([^>]*)>" % el, html, re.I):
                    for u in re.findall(literal, attrs, re.I):
                        code_hosts.setdefault((directive, _norm(u)), set()).add(tid)
            # image pixels built in JavaScript: new Image() then .src = "https://..."
            if re.search(r"new\s+Image\s*\(", html):
                for u in re.findall(r"""\.src\s*=\s*\\?["']((?:https?:)?//[^"'\\]+)""", html):
                    code_hosts.setdefault(("img-src", _norm(u)), set()).add(tid)
    for ep in view.get("server_side") or []:
        raw = (ep.get("endpoint") or "").strip()
        e = _norm(raw)
        if raw and not re.match(r"(?i)^(https?:)?//", raw):
            notes.append({"vendor": "Server-side endpoint", "note": "%r is written without protocol: checked as https://%s; "
                          "the live check shows where the hits really go" % (raw, raw.split("/")[0])})
        if e and urlsplit(e).hostname:
            tags = sorted({str(h.get("tag_id")) for h in ep.get("hits", [])} | set(map(str, ep.get("declared_by", []))))
            add("Server-side endpoint " + urlsplit(e).hostname, {d: [e] for d in ("img-src", "connect-src", "frame-src")}, ",".join(tags))
            DOCS["Server-side endpoint " + urlsplit(e).hostname] = GOOGLE_DOC
    alltxt = json.dumps([view.get("tags"), view.get("variables"), (view.get("meta") or {}).get("matomo_configs")], ensure_ascii=False)
    if any(k.startswith("Matomo") for k in products):
        if re.search(r"""alwaysUseSendBeacon\\?["']?\s*[:=]\s*(true|True|1)""", alltxt):
            notes.append({"vendor": "Matomo", "note": "the configuration sets alwaysUseSendBeacon: hits go through connect-src; "
                          "img-src is only a fallback (a missing img-src is then minor)"})
    if (view.get("platform") or "").startswith("Matomo") or "MTM" in (view.get("platform") or ""):
        notes.append({"vendor": "Matomo Tag Manager", "note": "the container file itself must load: script-src-elem must allow "
                      "the host serving container_<ID>.js (the instance or cdn.matomo.cloud), read in the page's loader"})
    if "Google Analytics 4" in products and view.get("server_side"):
        notes.append({"vendor": "Google Analytics 4", "note": "GA4 hits go to the server endpoint: gtag.js still loads from "
                      "www.googletagmanager.com, and the GA4 collection hosts matter for the hits sent without the "
                      "transport (family 4); Google's CSP guide does not say which of them a server setup still needs"})
    tlds = [x.strip().lstrip(".") for x in (google_tld or "").split(",") if x.strip()]
    for p in products.values():
        req = {}
        for d, srcs in p["requirements"].items():
            out = []
            for s in srcs:
                if "<TLD>" in s:
                    out += [s.replace("<TLD>", x) for x in tlds]
                else:
                    out.append(s)
            req[d] = out
        p["requirements"] = req
    if not tlds and any(k in products for k in ("Google Ads",)):
        notes.append({"vendor": "Google", "note": "pass --google-tld (e.g. fr): Google Ads calls www.google.<TLD> of the visitor's "
                      "country, which a policy must list one TLD at a time"})
    return products, code_hosts, notes


def _norm(u):
    u = u.strip()
    if u.startswith("//"):
        return "https:" + u
    if u and not re.match(r"(?i)^[a-z][a-z0-9+.-]*://", u):
        return "https://" + u      # a host written without protocol (e.g. a server container URL)
    return u


def snippet_nonce(html):
    """The GTM snippet of the page: does its inline script carry a nonce, and does it pass it to gtm.js?"""
    if not html:
        return None
    for m in re.finditer(r"<script\b([^>]*)>(.*?)</script>", html, re.I | re.S):
        if "googletagmanager.com/gtm.js" in m.group(2) or "gtm.js?id=" in m.group(2):
            return {"inline_nonce": bool(re.search(r"\bnonce\s*=", m.group(1), re.I)),
                    "passes_nonce": bool(re.search(r"setAttribute\(\s*['\"]nonce|\.nonce\s*=", m.group(2)))}
    return None


def inline_html_tags(view):
    out = []
    for t in view.get("tags", []):
        if _type(t) != "html" or t.get("infrastructure") or not str(t.get("status", "active")).lower().startswith("activ"):
            continue
        html = json.dumps(t.get("params"), ensure_ascii=False)
        for m in re.finditer(r"<script\b([^>]*)>", html, re.I):
            attrs = m.group(1)
            if not re.search(r"\b(src|data-gtmsrc)\s*=", attrs, re.I):
                out.append(str(t.get("id")))
                break
    return out


def js_variables(view):
    return [v.get("id") for v in view.get("variables", []) if str(v.get("type", "")).lstrip("_") == "jsm"]


# --- comparison -----------------------------------------------------------------------------------
def _label(directive, applied):
    """The directive needed, and the one of the policy that decides it when it falls back (to fix the policy)."""
    return directive if not applied or applied == directive else "%s (falls back to %s)" % (directive, applied)


def _probe(src):
    """A URL standing for a requirement: *.x.com is probed with a subdomain no policy lists by name."""
    return urlsplit(src.replace("://*.", "://csp-probe-subdomain."))


def check_page(url, policies, view, products, code_hosts, html=None):
    page = urlsplit(url)
    res = {"page": url, "policies": [{"kind": p["kind"], "from": p["from"], "text": p["text"]} for p in policies], "findings": []}
    if not policies:
        res["findings"].append({"what": "no Content-Security-Policy on this page: nothing is blocked by a policy", "blocks": None})
        return res
    for pol in policies:
        blocks = pol["kind"] == "enforced"
        pre = {"policy": pol["kind"] + " (" + pol["from"] + ")", "blocks": blocks}
        tr = script_traits(pol)
        if tr["restricted"]:
            # the container itself
            gtm = urlsplit("https://www.googletagmanager.com/gtm.js")
            ok, _ = url_allowed(pol, "script-src-elem", gtm, page)
            if tr["strict_dynamic"] or tr["nonce"]:
                snip = snippet_nonce(html)
                if snip is None:
                    state = "allowed if the container snippet carries the nonce (nonce-aware snippet)" if not tr["strict_dynamic"] else \
                        "allowed if the snippet's inline script carries the nonce ('strict-dynamic' then trusts gtm.js)"
                    res["findings"].append(dict(pre, what="container loading", detail=state + "; pass the page HTML to check it"))
                elif not snip["inline_nonce"] or (not tr["strict_dynamic"] and not snip["passes_nonce"] and not ok):
                    res["findings"].append(dict(pre, what="container loading", detail="the snippet in the page " + (
                        "has no nonce" if not snip["inline_nonce"] else "does not pass the nonce to gtm.js (classic snippet)")
                        + ": the policy blocks the container, no tag runs"))
            elif not ok or not tr["inline_allowed"]:
                miss = ([] if ok else ["www.googletagmanager.com"]) + ([] if tr["inline_allowed"] else ["'unsafe-inline' (inline snippet)"])
                res["findings"].append(dict(pre, what="container loading", missing=miss, directive=tr["directive"],
                                            detail="the policy does not allow the container snippet: no tag of this container runs"))
            inl = inline_html_tags(view)
            if inl and not tr["inline_allowed"]:
                mtm = "Matomo" in (view.get("platform") or "")
                why = ("a nonce may not cover them: Matomo Tag Manager inserts them as new scripts, and whether it copies "
                       "the page's nonce is not documented (confirm in the console)" if mtm else
                       "a nonce does not cover them: GTM recreates inline scripts without the nonce, even one written in "
                       "the tag") if tr["nonce"] else "'unsafe-inline' or 'strict-dynamic' missing"
                res["findings"].append(dict(pre, what="custom HTML tags with an inline script are blocked", tags=inl,
                                            directive=tr["directive"], detail=why))
            jv = js_variables(view)
            if jv and not tr["eval_allowed"]:
                res["findings"].append(dict(pre, what="Custom JavaScript variables return an empty value ('unsafe-eval' missing)",
                                            variables=jv, detail="no error is shown; the tags, triggers and conditions "
                                            "that read them get an empty value"))
        for prod, p in products.items():
            missing, partial = {}, {}
            for d, srcs in p["requirements"].items():
                for s in srcs:
                    ok, name = url_allowed(pol, d, _probe(s), page)
                    if ok is None:                       # strict-dynamic: scripts injected by GTM are trusted
                        continue
                    if not ok:
                        named = "*." in s and any(x.lower().endswith(s.split("*.")[1]) for x in (effective(pol["directives"], d)[1] or []))
                        (partial if named else missing).setdefault(_label(d, name), []).append(s.replace("https://", ""))
            if missing or partial:
                f = dict(pre, what=prod, tags=p["tags"], source=DOCS.get(prod, ""), missing=missing)
                if partial:
                    f["partial"] = {d: [x + " (only some subdomains listed)" for x in v] for d, v in partial.items()}
                res["findings"].append(f)
        for (d, u), tags in sorted(code_hosts.items()):
            ok, name = url_allowed(pol, d, urlsplit(u), page)
            if ok is False:
                res["findings"].append(dict(pre, what="host read in the code", tags=sorted(tags), directive=d,
                                            missing={_label(d, name): [urlsplit(u).hostname]}))
    # a report-only policy blocks nothing: one line saying what it would block if it were enforced
    collapsed, ro = [], {}
    for f in res["findings"]:
        if f.get("blocks") is False:
            ro.setdefault(f["policy"], []).append(f["what"] + (" (tags %s)" % ", ".join(f["tags"]) if f.get("tags") else ""))
        else:
            collapsed.append(f)
    for pol, items in ro.items():
        collapsed.append({"policy": pol, "blocks": False, "what": "report-only policy: blocks nothing today; if it were enforced "
                          "it would block: " + "; ".join(items)})
    res["findings"] = collapsed
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--view", required=True)
    ap.add_argument("--page", nargs="+", action="append", required=True, metavar=("URL", "HEADERS [HTML]"))
    ap.add_argument("--google-tld", default="")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    view = json.load(open(a.view, encoding="utf-8"))
    products, code_hosts, notes = needs(view, a.google_tld)
    out = {"products": {k: v["tags"] for k, v in products.items()}, "notes": notes, "pages": [],
           "code_hosts": sorted({urlsplit(u).hostname for (d, u) in code_hosts if urlsplit(u).hostname})}
    for pg in a.page:
        if len(pg) < 2:
            ap.error("--page needs URL and HEADERS_FILE")
        html = open(pg[2], encoding="utf-8", errors="replace").read() if len(pg) > 2 else None
        headers = open(pg[1], encoding="utf-8", errors="replace").read()
        unread = page_not_read(headers, html)
        if unread:
            out["pages"].append({"page": pg[0], "policies": [], "findings": [{"what": unread, "blocks": None}]})
            continue
        pols = read_policies(headers, html)
        out["pages"].append(check_page(pg[0], pols, view, products, code_hosts, html))
    if a.out:
        json.dump(out, open(a.out, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print("Products : " + ("; ".join("%s (tags %s)" % (k, ", ".join(v)) for k, v in out["products"].items()) or "none recognised"))
    hosts = sorted({urlsplit(u).hostname for (d, u) in code_hosts if urlsplit(u).hostname})
    print("Checked  : %d products from their documentation; hosts read in the code: %s" % (
        len(products), ", ".join(hosts) if hosts else "none"))
    for n in notes:
        print("Note     : %s: %s" % (n["vendor"], n["note"]))
    for r in out["pages"]:
        print("\nPage     : " + r["page"])
        for p in r["policies"]:
            print("  Policy : %s (%s) %s" % (p["kind"], p["from"], p["text"][:160] + ("…" if len(p["text"]) > 160 else "")))
        for f in r["findings"]:
            tag = "[report-only, blocks nothing] " if f.get("blocks") is False else ""
            miss = "; ".join("%s: %s" % (d, ", ".join(v)) for d, v in (f.get("missing") or {}).items()) if isinstance(f.get("missing"), dict) \
                else ", ".join(f.get("missing") or [])
            part = "; ".join("%s: %s" % (d, ", ".join(v)) for d, v in (f.get("partial") or {}).items())
            who = " tags %s" % ", ".join(f["tags"]) if f.get("tags") else (" variables %s" % ", ".join(f["variables"]) if f.get("variables") else "")
            line = "  - %s%s%s" % (tag, f["what"], who)
            if miss: line += " | not allowed: " + miss
            if part: line += " | " + part
            if f.get("detail"): line += " | " + f["detail"]
            if f.get("source"): line += " | requirement: " + f["source"]
            print(line)
    return out


if __name__ == "__main__":
    main()
