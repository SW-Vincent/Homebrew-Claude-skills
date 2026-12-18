#!/usr/bin/env python3
"""Live check of a site from the cloud workspace with headless Chrome (Playwright).

One run = one scenario in a fresh session: load a page, optionally make a consent choice, optionally
run a simulation, optionally open a next page. Everything is recorded IN FULL on disk (HAR + JSON);
only a short summary is printed, and every value cut in the summary says so (…[+N chars]).

  python3 live_playwright.py run --url URL --name NAME [options]
  python3 live_playwright.py find RUN.json PATTERN        # search the full record (regex, case-insensitive)
  python3 live_playwright.py geo                          # country the sites see (run it first)

Main options of `run`:
  --choice none|accept|refuse      consent choice after the load (CMP buttons, or the CMP API)
  --cmp auto|didomi|onetrust|cookiebot|axeptio|tarteaucitron
  --accept-selector / --refuse-selector   CSS selectors when the CMP is not recognised
  --choice-js JS                    custom choice (e.g. a partial choice through the CMP API)
  --force-country XX               Didomi only: forces the country Didomi uses (window.didomiConfig.user.country)
  --land-params "a=1&b=2"          appended to the landing URL (test click IDs: gclid, fbclid, li_fat_id, msclkid)
  --action-js JS                    run after the choice (e.g. a dataLayer.push simulation)
  --drop-hosts h1,h2                requests to these hosts are recorded, then aborted (simulation without hits)
  --drop-urls REGEX                 requests whose URL matches are recorded, then aborted (e.g. hits to a host that also serves the container)
  --expect-vendors a,b              Didomi: the run is INVALID unless these IDs are in didomiVendorsEnabled after the choice
  --block-cmp                       block the usual CMP script hosts (Didomi, OneTrust, Cookiebot, Axeptio, Usercentrics...)
  --header-host HOST --header "Name: value"   add a header to requests to HOST (e.g. server-side preview)
  --server-host h1,h2               the client's server-side endpoint(s): every request to them except scripts is
                                    recorded and answered locally (204), so no test hit reaches the client's server
  --allow-server-hits               let those requests through (only after the user agreed, time noted): the
                                    server's answers (pixels and calls it asks the browser to make) are then read
  --next URL                        open a second page after the choice
  --screenshot                      save a screenshot (PNG) after each step
  --wait SECONDS                    wait after each step (default 7)
  --out DIR                         output folder (default ./live)
"""
import argparse, json, os, re, sys, time
from datetime import datetime, timezone
from urllib.parse import urlsplit, parse_qsl

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")
CMP_BUTTONS = {  # accept, refuse. Didomi is tested; the others follow the vendors' usual IDs (not verified)
    "didomi": ("#didomi-notice-agree-button", "#didomi-notice-disagree-button, .didomi-continue-without-agreeing"),
    "onetrust": ("#onetrust-accept-btn-handler", "#onetrust-reject-all-handler"),
    "cookiebot": ("#CybotCookiebotDialogBodyLevelButtonLevelOptinAllowAll, #CybotCookiebotDialogBodyButtonAccept",
                  "#CybotCookiebotDialogBodyButtonDecline"),
    "axeptio": ("#axeptio_btn_acceptAll", "#axeptio_btn_dismiss"),
    "tarteaucitron": ("#tarteaucitronPersonalize2", "#tarteaucitronAllDenied2"),
}
CMP_API = {
    "didomi": ("window.Didomi && Didomi.setUserAgreeToAll()", "window.Didomi && Didomi.setUserDisagreeToAll()"),
    "onetrust": ("window.OneTrust && OneTrust.AllowAll()", "window.OneTrust && OneTrust.RejectAll()"),
    "cookiebot": ("window.Cookiebot && Cookiebot.submitCustomConsent(true,true,true)",
                  "window.Cookiebot && Cookiebot.submitCustomConsent(false,false,false)"),
}
DETECT_JS = """() => window.Didomi ? 'didomi' : window.OneTrust ? 'onetrust' : window.Cookiebot ? 'cookiebot'
  : (window.axeptioSDK || window._axcb) ? 'axeptio' : window.tarteaucitron ? 'tarteaucitron' : null"""
STATE_JS = r"""() => {
  const safe = v => { try { return JSON.parse(JSON.stringify(v)); } catch (e) { return String(v); } };
  const r = {url: location.href, title: document.title};
  r.dataLayer = (window.dataLayer || []).map(e => safe(e && e.length !== undefined && !Array.isArray(e) ? Array.from(e) : e));
  if (window.Didomi && Didomi.getConfig) {
    const d = {};
    try { d.notice_visible = Didomi.notice.isVisible(); } catch (e) {}
    const last = (window.dataLayer || []).filter(e => e && e.event === 'didomi-consent').pop();
    if (last) { d.regulation = last.didomiRegulationName; d.didomiVendorsEnabled = last.didomiVendorsEnabled;
                d.didomiVendorsConsent = last.didomiVendorsConsent; }
    if (last) d.vendors_in_notice = [last.didomiVendorsEnabled, last.didomiVendorsDisabled, last.didomiVendorsUnknown]
        .filter(Boolean).join(',').split(',').filter(Boolean);  // not Didomi.getVendors(): that is the whole catalogue
    r.didomi = d;
  }
  try { r.google_consent = Object.fromEntries(Object.entries(google_tag_data.ics.entries)
          .map(([k, v]) => [k, {default: v.default, update: v.update}])); } catch (e) {}
  r.consent_scripts = Array.from(document.querySelectorAll('script[type^="didomi"], script[data-vendor], script[type="text/plain"]'))
     .map(s => ({type: s.type, vendor: s.getAttribute('data-vendor'), src: s.src || null}));
  return r;
}"""


def didomi_country_init(country):
    # The page usually assigns window.didomiConfig = {...}: keep user.country through a setter.
    return """(() => { let cfg = {user: {country: '%s'}};
      Object.defineProperty(window, 'didomiConfig', {configurable: true, get() { return cfg; },
        set(v) { cfg = Object.assign({}, v || {}, {user: Object.assign({}, (v && v.user) || {}, {country: '%s'})}); }});
    })();""" % (country, country)


def host_matches(host, hosts):
    return any(host == h or host.endswith("." + h) for h in hosts)


def server_request_kept(resource_type):
    """Requests to the server endpoint that are let through even when hits are intercepted: the scripts it
    serves (a first-party gtm.js or Google tag loader, whatever its path). Everything else (fetch, xhr, ping
    or beacon, image, the service-worker iframe and its document) can carry a hit."""
    return resource_type in ("script", "stylesheet", "font")


def parse_server_commands(body):
    """Reads the answer of a server-side endpoint to a Google tag hit: a stream of
    'event: message' / 'data: {...}' lines, each asking the browser to call a URL (send_pixel, fetch,
    fallback_url...). Returns [{"command": ..., "url": ...}]."""
    out = []
    for line in (body or "").splitlines():
        line = line.strip()
        if not line.startswith("data:"):
            continue
        try:
            d = json.loads(line[5:].strip())
        except ValueError:
            continue
        if not isinstance(d, dict):
            continue
        for k, v in d.items():
            urls = v if isinstance(v, list) else [v]
            for u in urls:
                if isinstance(u, dict):
                    u = u.get("url") or u.get("fallback_url") or json.dumps(u)
                if isinstance(u, str) and u.startswith(("http://", "https://", "/")):
                    out.append({"command": k, "url": u})
    return out


def cut(v, n=160):
    v = "" if v is None else str(v)
    return v if len(v) <= n else v[:n] + "…[+%d chars]" % (len(v) - n)


def run(a):
    from playwright.sync_api import sync_playwright
    os.makedirs(a.out, exist_ok=True)
    base = os.path.join(a.out, a.name)
    started = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    print("Started %s (production hits may leave from now on)" % started, flush=True)
    errors = []
    T0 = time.time(); phase = {"p": "load"}; reqs = {}; order = []; console = []
    drop = [h.strip() for h in (a.drop_hosts or "").split(",") if h.strip()]
    if a.block_cmp:  # as a cookie-banner blocker or a CDN outage would
        drop += ["privacy-center.org", "cookielaw.org", "onetrust.com", "cookiebot.com", "axept.io",
                 "usercentrics.eu", "trustcommander.net", "sirdata.com", "quantcast.com", "iubenda.com"]
    url = a.url + (("&" if "?" in a.url else "?") + a.land_params if a.land_params else "")
    drop_rx = re.compile(a.drop_urls) if a.drop_urls else None
    server = [h.strip() for h in (a.server_host or "").split(",") if h.strip()]
    if server and not a.allow_server_hits:
        print("Server endpoint(s) %s: hits recorded and answered locally, none reaches the client's server" % ", ".join(server), flush=True)
    elif server:
        print("Server endpoint(s) %s: HITS ALLOWED, test hits reach the client's server from now on" % ", ".join(server), flush=True)
    server_log = []
    with sync_playwright() as p:
        br = p.chromium.launch(channel="chrome", headless=True, args=["--disable-blink-features=AutomationControlled"])
        routed = bool(drop or drop_rx or server or (a.header_host and a.header))
        # a service worker sends requests that no route sees (the Google tag's server-side iframe uses one):
        # block them whenever requests are to be cut or watched
        ctx = br.new_context(locale=a.locale, timezone_id=a.timezone, user_agent=UA,
                             viewport={"width": 1366, "height": 900}, record_har_path=base + ".har", record_har_content="embed",
                             service_workers="block" if routed else "allow")
        if a.force_country:
            ctx.add_init_script(didomi_country_init(a.force_country))
        page = ctx.new_page()
        cdp = ctx.new_cdp_session(page); cdp.send("Network.enable")

        def on_cdp(e):
            ini = e.get("initiator", {}); frames = []; st = ini.get("stack")
            while st:
                frames += [f.get("url", "") for f in st.get("callFrames", [])]; st = st.get("parent")
            reqs.setdefault(e["request"]["url"], []).append({  # one queue per URL: the same URL can load several times
                "type": ini.get("type"), "url": ini.get("url"), "stack": list(dict.fromkeys(f for f in frames if f))[:8]})
        cdp.on("Network.requestWillBeSent", on_cdp)

        def on_req(r):
            rec = {"t": round(time.time() - T0, 2), "phase": phase["p"], "method": r.method, "type": r.resource_type,
                   "url": r.url, "post": None}
            # status, cookies sent and cookies set are filled from the HAR after the run: blocking calls
            # inside these handlers make Playwright skip events
            try: rec["post"] = r.post_data
            except Exception: pass
            order.append(rec)
        page.on("request", on_req)

        NOISE = re.compile(r"GL Driver Message|GPU stall|Permissions policy violation: unload", re.I)
        page.on("console", lambda m: console.append({"phase": phase["p"], "type": m.type, "text": m.text})
                if m.type in ("error", "warning") and not NOISE.search(m.text) else None)
        page.on("pageerror", lambda e: console.append({"phase": phase["p"], "type": "pageerror", "text": str(e)}))

        def router(route):  # one router, checked in this order: the server endpoint first
            r = route.request; host = urlsplit(r.url).netloc
            if server and host_matches(host, server) and not server_request_kept(r.resource_type):
                server_log.append({"t": round(time.time() - T0, 2), "phase": phase["p"], "method": r.method,
                                   "type": r.resource_type, "url": r.url,
                                   "action": "passed" if a.allow_server_hits else "intercepted"})
                if not a.allow_server_hits:
                    return route.fulfill(status=204, body="")
            if drop and host_matches(host, drop):
                return route.abort()
            if drop_rx and drop_rx.search(r.url):
                return route.abort()
            if a.header_host and a.header and host == a.header_host:
                k, v = a.header.split(":", 1)
                return route.continue_(headers={**r.headers, k.strip(): v.strip()})
            return route.continue_()
        if routed:
            ctx.route("**/*", router)  # the context, not the page: iframes and popups too

        snaps, cookies, navs, returns = {}, {}, [], {}
        page.on("framenavigated", lambda fr: navs.append({"t": round(time.time() - T0, 2), "phase": phase["p"], "url": fr.url})
                if fr == page.main_frame else None)

        def step(label, fn):  # a failing step is recorded, the run goes on and the records are still written
            try: return fn()
            except Exception as e:
                errors.append({"phase": phase["p"], "step": label, "error": str(e)[:2000]})
                print("ERROR in %s (%s): %s" % (label, phase["p"], cut(str(e), 300)), flush=True)
        resp = None
        resp = step("goto", lambda: page.goto(url, wait_until="load", timeout=60000))
        page.wait_for_timeout(a.wait * 1000)
        cmp = a.cmp if a.cmp != "auto" else step("detect cmp", lambda: page.evaluate(DETECT_JS))
        snaps["load"] = step("state", lambda: page.evaluate(STATE_JS)) or {}; cookies["load"] = ctx.cookies()
        shot = lambda ph: a.screenshot and step("screenshot", lambda: page.screenshot(path="%s_%s.png" % (base, ph)))
        shot("load")
        how = None
        if a.choice_js or a.choice in ("accept", "refuse"):
            phase["p"] = a.choice if not a.choice_js else "custom_choice"
            if a.choice_js:
                ret = step("choice-js", lambda: {"value": page.evaluate("() => { %s }" % a.choice_js)})
                if ret is not None: how = "choice-js"; returns["choice-js"] = ret["value"]
            else:
                i = 0 if a.choice == "accept" else 1
                sel = (a.accept_selector if i == 0 else a.refuse_selector) or (CMP_BUTTONS.get(cmp, (None, None))[i])
                if sel:
                    try:
                        el = page.locator(sel).first
                        if el.is_visible(timeout=4000): el.click(); how = "click " + sel
                    except Exception: pass
                if not how and cmp in CMP_API:
                    if step("cmp api", lambda: page.evaluate("() => { %s }" % CMP_API[cmp][i]) or True): how = "api " + cmp
            page.wait_for_timeout(a.wait * 1000)
            snaps[phase["p"]] = step("state", lambda: page.evaluate(STATE_JS)) or {}; cookies[phase["p"]] = ctx.cookies()
            shot(phase["p"])
        if a.action_js:
            phase["p"] = "action"
            ret = step("action-js", lambda: {"value": page.evaluate("() => { %s }" % a.action_js)})
            if ret is not None: returns["action-js"] = ret["value"]
            page.wait_for_timeout(a.wait * 1000)
            snaps["action"] = step("state", lambda: page.evaluate(STATE_JS)) or {}; cookies["action"] = ctx.cookies()
        if a.next:
            phase["p"] = "next"
            step("goto next", lambda: page.goto(a.next, wait_until="load", timeout=60000)); page.wait_for_timeout(a.wait * 1000)
            snaps["next"] = step("state", lambda: page.evaluate(STATE_JS)) or {}; cookies["next"] = ctx.cookies()
            shot("next")
        ctx.close(); br.close()
    har = {}
    try:
        for e in json.load(open(base + ".har"))["log"]["entries"]:
            har.setdefault((e["request"]["method"], e["request"]["url"]), []).append(e)
    except Exception as e:
        errors.append({"phase": "end", "step": "read HAR", "error": str(e)})
    har_entries = [e for es in har.values() for e in es]  # the loop below empties `har`
    missing_vendors = []
    if a.expect_vendors:
        last = [v_ for k_, v_ in snaps.items() if k_ != "load" and isinstance(v_, dict)]
        en = ((last[-1] if last else snaps.get("load") or {}).get("didomi") or {}).get("didomiVendorsEnabled") or ""
        have = set(x for x in en.split(",") if x)
        missing_vendors = [v.strip() for v in a.expect_vendors.split(",") if v.strip() and v.strip() not in have]
    for rec in order:
        q = reqs.get(rec["url"]); rec["initiator"] = q.pop(0) if q else None
        hq = har.get((rec["method"], rec["url"]))
        if hq:
            e = hq.pop(0); resp_ = e.get("response", {})
            rec["status"] = resp_.get("status")
            sc = [h["value"] for h in resp_.get("headers", []) if h["name"].lower() == "set-cookie"]
            rec["set_cookie"] = [v.split(";")[0].split("=")[0] for line in sc for v in line.split("\n") if v] or \
                                [c["name"] for c in resp_.get("cookies", [])]
            sent = [h["value"] for h in e["request"].get("headers", []) if h["name"].lower() == "cookie"]
            rec["cookies_sent"] = sorted({c.split("=")[0].strip() for v in sent for c in v.split(";") if c.strip()}) or \
                                  [c["name"] for c in e["request"].get("cookies", [])]
        u = urlsplit(rec["url"]); rec["host"] = u.netloc; rec["params"] = parse_qsl(u.query, keep_blank_values=True)
    escaped, commands = [], []
    if server:  # cross-check: a request to the endpoint the router never saw went out on its own
        seen = {x["url"] for x in server_log}
        escaped = [{"phase": r["phase"], "type": r["type"], "url": r["url"], "status": r.get("status")} for r in order
                   if host_matches(r["host"], server) and not server_request_kept(r["type"]) and r["url"] not in seen]
        for e in har_entries:
            u_ = e["request"]["url"]
            if not host_matches(urlsplit(u_).netloc, server):
                continue
            cmds = parse_server_commands(((e.get("response") or {}).get("content") or {}).get("text") or "")
            if cmds and a.allow_server_hits:
                commands.append({"hit": u_, "commands": cmds})
    ended = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    out = {"scenario": a.name, "url": url, "status": resp.status if resp else None, "started": started, "ended": ended,
           "cmp": cmp, "choice": a.choice, "choice_how": how, "force_country": a.force_country, "dropped_hosts": drop,
           "choice_label": "custom (choice-js)" if a.choice_js else a.choice, "errors": errors, "navigations": navs,
           "script_returns": returns,
           "valid": not ((a.choice_js or a.choice in ("accept", "refuse")) and not how) and not any(e["step"] in ("goto", "choice-js", "action-js") for e in errors)
                    and not missing_vendors,
           "missing_vendors": missing_vendors,
           "snapshots": snaps, "cookies": {k: [{"name": c["name"], "domain": c["domain"], "httpOnly": c["httpOnly"],
                                                "expires_days": round((c["expires"] - time.time()) / 86400) if c.get("expires", -1) > 0 else "session"}
                                               for c in v] for k, v in cookies.items()},
           "server_hosts": server, "server_hits_allowed": bool(a.allow_server_hits), "server_log": server_log,
           "server_escaped": escaped, "server_commands": commands,
           "requests": order, "console": console}
    json.dump(out, open(base + ".json", "w"), ensure_ascii=False, indent=1)
    summary(out, base)


def summary(o, base):
    if not o.get("valid", True):
        print("SCENARIO INVALID: the choice or a script step was not applied (see ERROR lines%s); do not read it as the intended state."
              % ("; vendors not enabled: " + ", ".join(o["missing_vendors"]) if o.get("missing_vendors") else ""))
    print("Scenario %s | %s | HTTP %s | %s -> %s" % (o["scenario"], o["url"], o["status"], o["started"], o["ended"]))
    if o.get("script_returns"): print("Script return values: %s" % {k: cut(json.dumps(v, ensure_ascii=False), 200) for k, v in o["script_returns"].items()})
    print("CMP: %s | choice: %s (applied by: %s) | forced country: %s" % (o["cmp"], o.get("choice_label", o["choice"]), o["choice_how"], o["force_country"]))
    for e in o.get("errors", []): print("ERROR %s / %s: %s" % (e["phase"], e["step"], cut(e["error"], 300)))
    if o.get("navigations"): print("Main-frame navigations: %s" % "; ".join("[%s] %s" % (n["phase"], cut(n["url"], 90)) for n in o["navigations"]))
    if o.get("server_hosts"):
        log = o.get("server_log") or []
        if o.get("server_hits_allowed"):
            print("Server endpoint: %d request(s) LET THROUGH to %s (test hits to exclude: %s -> %s)" % (
                len(log), ", ".join(o["server_hosts"]), o["started"], o["ended"]))
            for c in o.get("server_commands") or []:
                print("  server answer to %s asks the browser to call: %s" % (cut(c["hit"], 80), "; ".join(
                    "%s %s" % (x["command"], cut(x["url"], 110)) for x in c["commands"])))
            if log and not o.get("server_commands"):
                print("  no call returned by the server in the HAR (pixels, fetch): what it relays server to server is not visible here")
        else:
            print("Server endpoint: %d request(s) to %s intercepted and answered locally (204)%s" % (
                len(log), ", ".join(o["server_hosts"]),
                "" if o.get("server_escaped") else "; no other request to it seen (scripts it serves excepted)"))
        for x in o.get("server_escaped") or []:
            print("ALERT: request to the server endpoint not seen by the interception, it may have reached the server: [%s] %s %s (status %s)"
                  % (x["phase"], x["type"], cut(x["url"], 120), x["status"]))
    if o.get("dropped_hosts"): print("Dropped hosts (requests recorded, then aborted: nothing reached them): %s" % ", ".join(o["dropped_hosts"]))
    print("Full record: %s.json and %s.har (search them with `find` before stating that something is absent)" % (base, base))
    for ph, s in o["snapshots"].items():
        d = s.get("didomi")
        if d: print("  [%s] Didomi regulation=%s notice_visible=%s vendors_in_notice=%d enabled=%s consent(old variable)=%s" % (
            ph, d.get("regulation"), d.get("notice_visible"), len(d.get("vendors_in_notice") or []),
            cut(d.get("didomiVendorsEnabled")), cut(d.get("didomiVendorsConsent"))))
        gc = s.get("google_consent")
        if gc: print("  [%s] Google consent update: %s" % (ph, {k: v.get("update") for k, v in gc.items()}))
    print("Every host called, by phase (unfiltered inventory):")
    by = {}
    for r in o["requests"]: by.setdefault(r["phase"], {}).setdefault(r["host"], 0); by[r["phase"]][r["host"]] += 1
    for ph, hs in by.items(): print("  [%s] %s" % (ph, ", ".join("%s×%d" % (h, n) for h, n in sorted(hs.items(), key=lambda x: -x[1]))))
    print("Cookies by phase (H = HttpOnly):")
    for ph, cs in o["cookies"].items(): print("  [%s] %s" % (ph, ", ".join(sorted({c["name"] + ("(H)" if c["httpOnly"] else "") for c in cs}))))
    sc = [(r["phase"], r["host"], r["set_cookie"]) for r in o["requests"] if r.get("set_cookie")]
    if sc:
        print("Cookies set by response headers (first-party server cookies show here):")
        for ph, h, n in sc: print("  [%s] %s sets %s" % (ph, h, ", ".join(n)))
    KEEP = ("en", "tid", "gcs", "gcd", "_s", "_p", "dl")
    ga = []
    for r in o["requests"]:
        groups = [r["params"]]
        if r.get("post") and "en=" in r["post"]:  # GA4 hits batched in a POST body, one per line
            groups += [parse_qsl(line, keep_blank_values=True) for line in r["post"].splitlines() if "en=" in line]
        for g in groups:
            if any(k in ("en", "tid", "gcs") for k, _ in g):
                ga.append((r, {k: ("<present>" if re.search(r"user_data|email|phone|(^|\.)em$|(^|\.)ph$", k) else cut(v, 120))
                               for k, v in g if k in KEEP or k.startswith("ep.") or k.startswith("up.") or k in ("em", "ph")}))
    if ga:
        print("Hits with Google parameters (query and POST body; _s = hit counter, _p = page load ID; long values cut and marked):")
        for r, pv in ga:
            print("  [%s] %s%s %s" % (r["phase"], r["host"], cut(urlsplit(r["url"]).path, 50), pv))
    pe = [c for c in o["console"] if c["type"] == "pageerror"]
    if o["console"]: print("Page errors: %d, console errors/warnings: %d (details in the JSON)" % (len(pe), len(o["console"]) - len(pe)))


def find(path, pattern, include_scripts=False):
    o = json.load(open(path)); rx = re.compile(pattern, re.I); n = 0
    for r in o["requests"]:
        hay = r["url"] + "\n" + (r.get("post") or "") + "\n" + " ".join(r.get("set_cookie") or [])
        if rx.search(hay):
            n += 1; print("[%s] %s %s %s" % (r["phase"], r["method"], r["url"], ("POST " + r["post"]) if r.get("post") else ""))
    for ph, s in o["snapshots"].items():
        for m in rx.finditer(json.dumps(s, ensure_ascii=False)):
            n += 1; print("[%s] page state: …%s…" % (ph, json.dumps(s, ensure_ascii=False)[max(0, m.start() - 80): m.end() + 80]))
    for ph, cs in o["cookies"].items():
        for c in cs:
            if rx.search(c["name"]): n += 1; print("[%s] cookie %s (%s)" % (ph, c["name"], c["domain"]))
    har = path[:-5] + ".har"
    if os.path.exists(har):  # response bodies (e.g. pixels the server asks the browser to send)
        for e in json.load(open(har))["log"]["entries"]:
            txt = (e.get("response", {}).get("content", {}) or {}).get("text") or ""
            mime = (e.get("response", {}).get("content", {}) or {}).get("mimeType", "")
            if txt and not mime.startswith(("image/", "font/")) and (include_scripts or "javascript" not in mime):
                for m in rx.finditer(txt):
                    n += 1; print("response (%s) of %s: …%s…" % (mime or "no type", cut(e["request"]["url"], 90), txt[max(0, m.start() - 80): m.end() + 80].replace("\n", " ")))
                    break
    print("%d match(es) for /%s/ in the full record of %s (requests, page states, cookies, response bodies%s)" % (
        n, pattern, o["scenario"], "" if include_scripts else " except those served as JavaScript, images or fonts: add --include-scripts"))
    if n == 0: print("No match: absence in this browser record only. A server-side tag can still work without any browser trace.")


def geo():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(channel="chrome", headless=True, args=["--disable-blink-features=AutomationControlled"])
        pg = br.new_context(user_agent=UA).new_page()
        for u in ("https://ipinfo.io/json", "https://www.cloudflare.com/cdn-cgi/trace"):
            try: pg.goto(u, timeout=20000); print(u, "->", cut(pg.inner_text("body").replace("\n", " "), 400))
            except Exception as e: print(u, "-> error", e)
        br.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--url", required=True); r.add_argument("--name", required=True)
    r.add_argument("--choice", default="none", choices=["none", "accept", "refuse"])
    r.add_argument("--cmp", default="auto", choices=["auto"] + list(CMP_BUTTONS))
    r.add_argument("--accept-selector"); r.add_argument("--refuse-selector"); r.add_argument("--choice-js")
    r.add_argument("--force-country"); r.add_argument("--land-params"); r.add_argument("--action-js")
    r.add_argument("--drop-hosts"); r.add_argument("--block-cmp", action="store_true");
    r.add_argument("--drop-urls"); r.add_argument("--expect-vendors"); r.add_argument("--header-host"); r.add_argument("--header")
    r.add_argument("--server-host"); r.add_argument("--allow-server-hits", action="store_true")
    r.add_argument("--screenshot", action="store_true", help="save a screenshot after each step");
    r.add_argument("--next"); r.add_argument("--wait", type=float, default=7); r.add_argument("--out", default="live")
    r.add_argument("--locale", default="fr-FR"); r.add_argument("--timezone", default="Europe/Paris")
    f = sub.add_parser("find"); f.add_argument("path"); f.add_argument("pattern"); f.add_argument("--include-scripts", action="store_true")
    sub.add_parser("geo")
    a = ap.parse_args()
    {"run": run, "find": lambda a: find(a.path, a.pattern, a.include_scripts), "geo": lambda a: geo()}[a.cmd](a)
