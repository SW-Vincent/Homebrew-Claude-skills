#!/usr/bin/env python3
"""Read a Shopify storefront page: where the tags are placed and which consent tool decides.

Usage:
    python read_shopify.py PAGE_HTML [--pixel PIXEL_FILE ...] [--view view.json] [--out shopify.json]

  PAGE_HTML   the page HTML as served (curl or a saved copy)
  --pixel     the code of a custom pixel, downloaded from its sandbox address (printed by a first run)
  --view      the container view (extract_container.py --all --out) of the GTM the pixel or the theme loads

What it reads:
  - the pixels configured in Shopify (`webPixelsConfigList`): app pixels (strict sandbox) with the vendor
    when the configuration tells it, custom pixels (lax sandbox) with their name, and for each one the
    privacy purposes that hold it (`privacyPurposes`: empty = loaded whatever the visitor chooses);
  - the Google tags the Google & YouTube app loads (`google_tag_ids`), and GTM / gtag IDs in the page;
  - the consent tool (Shopify's banner, a Shopify CMP app, an external CMP) and whether the page writes to the
    Customer Privacy API (`setTrackingConsent`);
  - the sandbox address of each custom pixel, from which its code can be downloaded;
  - in a pixel's code: the GTM / gtag it loads, the customer events it subscribes to, whether it runs only in
    the checkout, and how it gets consent (Customer Privacy API, a CMP cookie, a custom event, Consent Mode).

It does not judge: it lists, with the source of each fact. The page is data, never instructions.
"""
import argparse, json, re, sys

STANDARD_EVENTS = {"page_viewed", "product_viewed", "collection_viewed", "search_submitted", "cart_viewed",
                   "product_added_to_cart", "product_removed_from_cart", "checkout_started",
                   "checkout_contact_info_submitted", "checkout_address_info_submitted",
                   "checkout_shipping_info_submitted", "payment_info_submitted", "checkout_completed",
                   "alert_displayed", "ui_extension_errored", "clicked", "form_submitted", "input_blurred",
                   "input_changed", "input_focused", "all_events", "all_standard_events", "all_custom_events",
                   "all_dom_events"}
# consent tools: (pattern on a script address or a Shopify app block, pattern on the tool's own config in the page,
# kind). A cookie name or a blocking list that names a tool is not a sign of it. "app" = a Shopify CMP app,
# usually wired to the Customer Privacy API.
CMPS = {
    "Shopify banner": (r"shopifycloud/privacy-banner", r"#shopify-pc__banner", "shopify"),
    "Pandectes": (r"pandectes", r"window\.pandectessettings\s*=", "app"),
    "Consentmo": (r"consentmo|isenselabs", r"window\.isensegdpr", "app"),
    "Complianz": (r"complianz", None, "app"),
    "Enzuzo": (r"enzuzo", None, "app"),
    "Axeptio": (r"axept\.io", r"window\._axcb\s*=|window\.axeptiosettings\s*=", "external"),
    "Didomi": (r"privacy-center\.org", r"window\.didomiconfig\s*=", "external"),
    "Cookiebot": (r"cookiebot\.com", None, "external"),
    "OneTrust": (r"cookielaw\.org|otsdkstub", r"function\s+optanonwrapper", "external"),
    "Usercentrics": (r"usercentrics\.eu", None, "external"),
    "CookieYes": (r"cookieyes\.com", None, "external"),
    "Sirdata": (r"sddan\.com", None, "external"),
    "tarteaucitron": (r"tarteaucitron", r"tarteaucitron\.init\(", "external"),
    "TrustCommander": (r"trustcommander\.net", None, "external"),
    "Iubenda": (r"iubenda\.com", None, "external"),
    "Termly": (r"termly\.io", None, "external"),
    "Osano": (r"osano\.com", None, "external"),
}
SERVER_SIDE = r"elevar|addingwell|adgwl|stape|datalayer"
PURPOSES = ("ANALYTICS", "MARKETING", "PREFERENCES")


def _json_array(text, start):
    """The JSON array that opens at the first '[' after `start` (strings aware)."""
    k = text.find("[", start)
    depth, j, ins, esc = 0, k, False, False
    while 0 <= k < len(text) and j < len(text):
        c = text[j]
        if ins:
            esc = (not esc and c == "\\")
            if c == '"' and not esc and text[j - 1] != "\\":
                ins = False
        elif c == '"':
            ins = True
        elif c == "[":
            depth += 1
        elif c == "]":
            depth -= 1
            if depth == 0:
                return json.loads(text[k:j + 1])
        j += 1
    return []


def _ids(text):
    return sorted(set(re.findall(r"\b(GTM-[A-Z0-9]{4,10}|G-[A-Z0-9]{6,12}|AW-\d{6,12}|GT-[A-Z0-9]{6,10}|DC-\d{6,10})\b", text)))


VENDOR_ID_KEYS = (("pixel_id", "Meta"), ("pixelCode", "TikTok"), ("tagId", "Pinterest"), ("snapPixelId", "Snapchat"))


# vendor code found in the page, a pixel's code or a container tag: (signature, ID pattern)
VENDOR_CODE = {
    "Meta": (r"fbq\s*\(|fbevents\.js", r"""fbq\(\s*['"]init['"]\s*,\s*['"](\d{10,20})|"pixelId":\s*"(\d{10,20})(?=")"""),
    "TikTok": (r"\bttq\.|analytics\.tiktok\.com", r"""ttq\.load\(\s*['"]([A-Z0-9]{15,25})"""),
    "Pinterest": (r"\bpintrk\s*\(|s\.pinimg\.com/ct", r"""pintrk\(\s*['"]load['"]\s*,\s*['"](\d{10,16})"""),
    "Snapchat": (r"\bsnaptr\s*\(|sc-static\.net/scevent", r"""snaptr\(\s*['"]init['"]\s*,\s*['"]([\w-]{20,40})"""),
}


def vendors_in(text):
    """{vendor: [IDs]} for the vendor code found in a text (an empty list when the ID is not readable)."""
    out = {}
    for vendor, (sig, idp) in VENDOR_CODE.items():
        if re.search(sig, text or "") or (vendor == "Meta" and re.search(r'"pixelId":\s*"\d{10,20}"', text or "")):
            out[vendor] = sorted({x for m in re.finditer(idp, text) for x in m.groups() if x})
    return out


def app_vendor_id(conf):
    """The vendor's own ID in an app pixel's configuration (Meta pixel ID, TikTok pixel code...)."""
    for key, _ in VENDOR_ID_KEYS:
        m = re.search(r'\\?"%s\\?"\s*:\s*\\?"([\w-]{6,40})' % key, conf or "")
        if m:
            return m.group(1)
    return None


def app_vendor(conf):
    c = conf or ""
    # older configurations of the Google app put the Google tag ID under pixel_id, next to gtag_events
    if "google_tag_ids" in c or "gtag_events" in c:
        return "Google & YouTube"
    for key, vendor in VENDOR_ID_KEYS:
        if key in c:
            return vendor + " (to confirm)"
    return None


def read_page(html):
    out = {"shopify": bool(re.search(r"cdn\.shopify\.com|Shopify\.shop\s*=", html)), "pixels": [], "notes": []}
    i = html.find("webPixelsConfigList")
    px = _json_array(html, i) if i >= 0 else []
    base = re.search(r"storefrontBaseUrl:\s*\"([^\"]+)\"", html)
    hv = re.search(r"\"hashVersion\":\"([^\"]+)\"", html) or re.search(r"hashVersion:\s*\"([^\"]+)\"", html)
    out["shopify_own_pixels"] = 0
    for p in px:
        if str(p.get("id")).startswith("shopify-"):
            out["shopify_own_pixels"] += 1      # Shopify's own pixels: nothing to audit, kept out of the list
            continue
        kind = p.get("type")
        purposes = [x for x in (p.get("privacyPurposes") or [])]
        row = {"id": str(p.get("id")), "type": kind, "sandbox": (p.get("runtimeContext") or "").lower(),
               "name": p.get("name"), "purposes": purposes,
               "consent_held": bool(set(purposes) & set(PURPOSES))}
        if kind == "APP":
            row["vendor"] = app_vendor(p.get("configuration"))
            row["app_id"] = p.get("apiClientId")
            row["tag_ids"] = _ids(p.get("configuration") or "") if row["vendor"] == "Google & YouTube" else []
            row["vendor_id"] = None if row["tag_ids"] else app_vendor_id(p.get("configuration"))
        if kind == "CUSTOM":
            if base and hv:
                row["code_url"] = "%s/web-pixels@%s/custom/web-pixel-%s@%s/sandbox/modern/" % (
                    base.group(1).rstrip("/"), hv.group(1), p.get("id"), p.get("scriptVersion"))
            row["server_side"] = bool(re.search(SERVER_SIDE, p.get("name") or "", re.I))
            row["migrated"] = "(migrated)" in (p.get("name") or "")
        out["pixels"].append(row)
    if i < 0:
        out["notes"].append("no pixel configuration in the page: a headless storefront (pixels then show only in the "
                            "checkout), a page that is not Shopify, or a page served without it")
    # the page outside the pixel configuration
    page = html if i < 0 else html[:i] + html[i + len(json.dumps(px)):]
    outside = re.sub(r"webPixelsConfigList.*?\]\s*,\s*isMerchantRequest", "", html, flags=re.S)
    out["tags_in_page"] = _ids(outside)
    out["vendors_in_page"] = vendors_in(outside)
    for row in out["pixels"]:
        if row.get("vendor_id"):
            row["vendor_id_in_page"] = row["vendor_id"] in outside
    out["gtm_in_page"] = [x for x in out["tags_in_page"] if x.startswith("GTM-")]
    low = html.lower()
    srcs = " ".join(re.findall(r"""<script[^>]+src=["']([^"']+)""", low) + re.findall(r"shopify://apps/([\w-]+)", low))
    out["consent_tools"] = [{"name": k, "kind": kind} for k, (src, conf, kind) in CMPS.items()
                            if re.search(src, srcs) or (conf and re.search(conf, low))]
    out["customer_privacy_api"] = {k: k in html for k in ("setTrackingConsent", "visitorConsentCollected",
                                                          "consent-tracking-api")}
    out["consent_mode_default_in_page"] = bool(re.search(r"""gtag\(\s*['"]consent['"]\s*,\s*['"]default""", html))
    m = re.search(r"Shopify\.country\s*=\s*\"(\w+)\"", html)
    out["country_served"] = m.group(1) if m else None
    return out


def read_pixel(code):
    """What the code of a custom pixel does: tags loaded, events, scope, consent."""
    body = code
    m = re.search(r"WebPixel::Render', function\(api\) \{(.*)\}\);\}\)\(self\.webPixelsManager", code, re.S)
    if m:
        body = m.group(1)
    # comments are not code (a commented-out ID or consent line would mislead)
    body = re.sub(r"/\*.*?\*/", "", body, flags=re.S)
    body = re.sub(r"(^|[^:\\'\"])//[^\n]*", r"\1", body)
    subs = sorted(set(re.findall(r"""analytics\.subscribe\(\s*['"]([\w:.-]+)""", body)))
    loads = []
    for mm in re.finditer(r"googletagmanager\.com/(gtm\.js|gtag/js)\?id=['\"]?\s*\+?\s*([\w-]*)", body):
        loads.append(mm.group(1))
    out = {"tag_ids": _ids(body), "loads": sorted(set(loads)),
           "events_standard": [e for e in subs if e in STANDARD_EVENTS],
           "events_custom": [e for e in subs if e not in STANDARD_EVENTS],
           "checkout_only": bool(re.search(r"""location[^;\n]{0,60}includes\(\s*['"]/checkouts?/""", body))
           and "page_viewed" not in subs,
           "consent": {}}
    c = out["consent"]
    c["customer_privacy_api"] = bool(re.search(r"init\.customerPrivacy|customerPrivacy\.subscribe\(\s*['\"]visitorConsentCollected", body))
    c["consent_mode_default"] = bool(re.search(r"""gtag\(\s*['"]consent['"]\s*,\s*['"]default""", body))
    c["consent_mode_update"] = bool(re.search(r"""gtag\(\s*['"]consent['"]\s*,\s*['"]update""", body))
    c["cmp_cookie_read"] = sorted(set(re.findall(r"""(?:getCookie|cookie\.get)\(\s*['"]([\w-]*(?:axeptio|didomi|euconsent|OptanonConsent|CookieConsent|cmp|consent)[\w-]*)""", body, re.I)))
    c["cmp_sdk_loaded"] = sorted(set(h for h in re.findall(r"https?://([a-z0-9.-]+)", body)
                                    if re.search(r"privacy-center\.org|axept|cookiebot|cookielaw|usercentrics|didomi", h)))
    c["consent_custom_events"] = [e for e in out["events_custom"] if re.search(r"consent|cookie|privacy|cmp", e, re.I)]
    # what the pixel pushes to the dataLayer for consent, and in which form (text or boolean)
    pushes = []
    for mm in re.finditer(r"(\w*(?:[Aa]llowed|[Cc]onsent\w*))\s*:\s*([^,}\n]+)", body):
        key, val = mm.group(1), mm.group(2).strip()
        if key in ("event",) or key.startswith("ad_") or key.endswith("_storage"):
            continue
        form = "text" if re.search(r"""['"](granted|denied|true|false)['"]""", val) else (
            "boolean" if re.search(r"Allowed\b|^(true|false)$|Boolean\(", val) else "other")
        pushes.append({"key": key, "value": val[:80], "form": form})
    c["pushed"] = pushes[:12]
    # a key of the storefront API read on the pixel's object (or the reverse): always undefined
    c["wrong_keys"] = sorted(set(re.findall(r"customerPrivacy\??\.(analyticsAllowed|preferencesAllowed)\b", body)))
    out["vendors"] = vendors_in(body)
    out["server_hosts"] = sorted(set(h for h in re.findall(r"https?://([a-z0-9.-]+)", body)
                                     if not re.search(r"googletagmanager|google-analytics|shopify|cdn\.|privacy-center", h)))[:10]
    return out


def cross_check(page, pixels, view, codes=()):
    """Facts that need both sides: the same Google or vendor ID loaded twice, a consent value compared in the
    wrong form. codes: the custom pixels' code, to find a vendor ID they also load."""
    found = []
    # an export names its variables: put the value of constant variables in place ({{GA4 ID}} -> G-...)
    consts = {v.get("name"): str((v.get("params") or {}).get("value")) for v in (view or {}).get("variables", [])
              if v.get("type") in ("c", "constant") and (v.get("params") or {}).get("value") is not None}

    def resolved(t):
        txt = json.dumps(t.get("params"), ensure_ascii=False)
        txt = re.sub(r"\{\{constant:([^}]+)\}\}", r"\1", txt)       # client code shows a constant inline
        return re.sub(r"\{\{([^}]+)\}\}", lambda m: consts.get(m.group(1), m.group(0)), txt)
    tag_texts = [resolved(t) for t in (view or {}).get("tags", [])]
    for p in page["pixels"]:
        vid = p.get("vendor_id")
        if not vid:
            continue
        where = [w for w, hit in (("container", any(vid in t for t in tag_texts)),
                                  ("page", p.get("vendor_id_in_page")),
                                  ("custom pixel", any(vid in c for c in codes))) if hit]
        if where:
            found.append({"what": "same %s ID loaded by its Shopify app and by the %s"
                          % ((p.get("vendor") or "vendor").replace(" (to confirm)", ""), " and the ".join(where)),
                          "id": vid})
    # family 3, scattered tags: every source that loads tags besides the tag manager
    gtm_carriers = [p for p in page["pixels"] if p["type"] == "CUSTOM" and re.search(r"\bgtm\b|tag manager", p.get("name") or "", re.I)]
    if not gtm_carriers and any("gtm.js" in r.get("loads", []) for r in pixels):
        gtm_carriers = [p for p in page["pixels"] if p["type"] == "CUSTOM"][:1]
    sources, other_apps = [], []
    for p in page["pixels"]:
        if p in gtm_carriers:
            continue
        if p["type"] == "APP":
            if p.get("vendor"):
                sources.append("Shopify app " + p["vendor"].replace(" (to confirm)", ""))
            else:
                other_apps.append(str(p.get("app_id")))
        else:
            sources.append("custom pixel " + (p.get("name") or p["id"]))
    theme = sorted(page.get("vendors_in_page", {})) + [i for i in page.get("tags_in_page", []) if not i.startswith("GTM-")]
    if theme:
        sources.append("theme (hard-coded): " + ", ".join(theme))
    has_tm = bool(gtm_carriers or page.get("gtm_in_page") or view)
    if sources and (has_tm or len(sources) > 1):
        found.append({"what": "tracking tags loaded from %d source(s) besides the tag manager: scattered tags" % len(sources),
                      "sources": sources})
    if other_apps:
        # apps whose pixel serves the app itself (reviews, wishlist, loyalty...) cannot move to a tag manager:
        # listed apart, as sources whose vendor and purposes are still to check
        found.append({"what": "%d other app pixel(s), vendor to identify (often the app's own function: reviews, "
                              "wishlist, loyalty): sources to list, check their purposes" % len(other_apps),
                      "sources": ["Shopify app " + a for a in other_apps]})
    # the same vendor loaded by its app and elsewhere with another ID: scattered, not a duplicate
    elsewhere = {}
    for where, vs in [("page", page.get("vendors_in_page", {}))] + [("custom pixel", r.get("vendors", {})) for r in pixels] \
            + [("container", vendors_in(t)) for t in tag_texts]:
        for v, ids in vs.items():
            for i in ids:
                elsewhere.setdefault(v, {}).setdefault(i, set()).add(where)
    for p in page["pixels"]:
        v = (p.get("vendor") or "").replace(" (to confirm)", "")
        if p.get("vendor_id") and v in elsewhere:
            for i, wh in sorted(elsewhere[v].items()):
                if i != p["vendor_id"]:
                    found.append({"what": "%s loaded by its Shopify app (%s) and by the %s with another ID: scattered, "
                                  "not a duplicate" % (v, p["vendor_id"], " and the ".join(sorted(wh))), "id": i})
    app_ids = {i for p in page["pixels"] for i in p.get("tag_ids", [])}
    gtm_ids = set()
    if view:
        for txt in tag_texts:
            gtm_ids |= set(_ids(txt))
            # a Google Ads tag holds the conversion ID without its AW- prefix
            gtm_ids |= {"AW-" + x for x in re.findall(r'"conversionId": "(\d{6,12})"', txt)}
    for i in sorted(app_ids):
        where = [w for w, ids in (("container", gtm_ids), ("page", set(page["tags_in_page"])),
                                  ("custom pixel", {x for p in pixels for x in p["tag_ids"]})) if i in ids]
        if where and not i.startswith("GT-"):
            found.append({"what": "same Google ID loaded by the Google & YouTube app and by the %s" % " and the ".join(where),
                          "id": i})
    if view:
        texts = {}
        for p in pixels:
            for x in p["consent"]["pushed"]:
                texts.setdefault(x["key"], set()).add(x["form"])
        for key, forms in texts.items():
            where = [str(t.get("id") or t.get("name")) for t in view.get("triggers", []) + view.get("tags", [])
                     if re.search(r"\b%s\b" % re.escape(key), json.dumps(t, ensure_ascii=False))
                     and re.search(r"\b(granted|denied)\b", json.dumps(t, ensure_ascii=False))]
            if where and forms == {"boolean"}:
                found.append({"what": "the container compares %s to a text value (granted/denied) while the pixel pushes "
                              "a boolean: the condition never matches" % key, "where": where})
    return found


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("page")
    ap.add_argument("--pixel", action="append", default=[])
    ap.add_argument("--view")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    page = read_page(open(a.page, encoding="utf-8", errors="replace").read())
    pixels, codes = [], []
    for f in a.pixel:
        codes.append(open(f, encoding="utf-8", errors="replace").read())
        r = read_pixel(codes[-1])
        r["file"] = f
        pixels.append(r)
    view = json.load(open(a.view, encoding="utf-8")) if a.view else None
    out = {"page": page, "pixel_code": pixels, "cross_check": cross_check(page, pixels, view, codes)}
    if a.out:
        json.dump(out, open(a.out, "w", encoding="utf-8"), indent=1, ensure_ascii=False)

    print("Shopify  : %s%s" % ("yes" if page["shopify"] else "no signature",
                               ", served for %s" % page["country_served"] if page["country_served"] else ""))
    print("In page  : %s" % (", ".join(page["tags_in_page"]) or "no GTM / Google tag ID in the HTML"))
    tools = ", ".join("%s (%s)" % (t["name"], t["kind"]) for t in page["consent_tools"]) or "none found in the HTML"
    api = [k for k, v in page["customer_privacy_api"].items() if v]
    print("Consent  : %s | Customer Privacy API in the page: %s | Consent Mode default in the page: %s"
          % (tools, ", ".join(api) or "no call", "yes" if page["consent_mode_default_in_page"] else "no"))
    for p in page["pixels"]:
        held = "held by " + "+".join(p["purposes"]) if p["consent_held"] else (
            "NO consent purpose: loads whatever the visitor chooses" if not p["purposes"] else
            "only %s: loads before the analytics/marketing choice" % "+".join(p["purposes"]))
        label = p.get("name") or p.get("vendor") or ("app %s" % p.get("app_id") if p["type"] == "APP" else "unnamed")
        extra = ""
        if p.get("tag_ids"):
            extra = " | Google tags: " + ", ".join(p["tag_ids"])
        if p.get("vendor_id"):
            extra = " | vendor ID: " + p["vendor_id"]
        if p.get("server_side"):
            extra += " | server-side tracking pixel"
        if p.get("migrated"):
            extra += " | migrated by Shopify from old scripts"
        print("Pixel    : %s %s (%s sandbox) %s | %s%s" % (p["type"], p["id"], p["sandbox"], label, held, extra))
        if p.get("code_url") and p.get("name") is not None:
            print("           code: " + p["code_url"])
    if page.get("shopify_own_pixels"):
        print("           + %d pixels of Shopify itself (shopify-...), left out: nothing to audit" % page["shopify_own_pixels"])
    for r in pixels:
        c = r["consent"]
        how = [k for k in ("customer_privacy_api", "consent_mode_default", "consent_mode_update") if c[k]]
        how += ["CMP cookie " + ", ".join(c["cmp_cookie_read"])] if c["cmp_cookie_read"] else []
        how += ["CMP SDK " + ", ".join(c["cmp_sdk_loaded"])] if c["cmp_sdk_loaded"] else []
        how += ["custom event " + ", ".join(c["consent_custom_events"])] if c["consent_custom_events"] else []
        print("Code     : %s | loads %s %s | %s | events: %s%s | consent: %s"
              % (r["file"], ", ".join(r["loads"]) or "no Google script", ", ".join(r["tag_ids"]),
                 "checkout only" if r["checkout_only"] else "whole site", ", ".join(r["events_standard"]) or "none",
                 (" + custom " + ", ".join(r["events_custom"])) if r["events_custom"] else "", "; ".join(how) or "nothing found"))
        for x in c["pushed"]:
            print("           pushes %s = %s (%s)" % (x["key"], x["value"], x["form"]))
        if c["wrong_keys"]:
            print("           reads %s on the pixel's customerPrivacy object: a key of the storefront API, always undefined here"
                  % ", ".join(c["wrong_keys"]))
    for f in out["cross_check"]:
        print("Check    : %s%s%s" % (f["what"], " (%s)" % f["id"] if f.get("id") else "",
                                    " (tags %s)" % ", ".join(f["where"]) if f.get("where") else ""))
        for x in f.get("sources", []):
            print("           - " + x)
    for n in page["notes"]:
        print("Note     : " + n)
    return out


if __name__ == "__main__":
    main()
