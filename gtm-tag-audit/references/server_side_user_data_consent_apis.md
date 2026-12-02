# Server-side tagging, user-provided data, vendor consent modes

Contents: 1. What the script gives you, 2. Server-side tagging, 3. User-provided data (enhanced
conversions, advanced matching), 4. Vendor consent modes other than Google's, 5. How this meets the
"first consented page view" check, 6. State of the verification.

These three questions cut across platforms: answer them for every container, in every mode.

## 1. What the script gives you

`extract_container.py` prints three summary lines (`Server`, `User data`, `Consent`) with the tag
IDs concerned, one `Endpoint` line per server endpoint, and writes in the view (`--out`):

- per tag, `signals`: `{"server_side": [...], "user_data": [...], "consent_api": [...]}`, short
  sentences saying what was found;
- per GTM tag, `event_parameters`: the rows of its settings tables (parameter name → what it reads);
- at the root, `server_side`: one entry per endpoint, with the tags that declare it and the list of
  hits routed to it (event name, parameters, user-provided data, ecommerce).

Signals are searched **in each tag's own text and in the variables it references**, never in the
tool's runtime library (which contains every keyword, `server_container_url` included). They are
pattern matches: a signal says "this is present in the tag", not "this works". No signal does not
mean absent: the logic may live in the page, in the CMP or in the server container.

## 2. Server-side tagging

**Signatures**

| Where | Signature | Meaning |
|---|---|---|
| GTM Google tag (`googtag`, older `gaawc`), configuration settings, directly or through a "Google tag: configuration settings" variable | `server_container_url` (current), `transport_url` (older) | all hits of this Google tag go to that endpoint instead of Google's collection domain |
| GTM GA4 event (`gaawe`) | same measurement ID as such a Google tag | the event inherits the endpoint: the script links it ("inherits from Google tag X") |
| GTM Google Ads tags | `enableTransportUrl` = true + `transportUrl` | conversion sent through the server container |
| Custom HTML, any platform | `gtag('config', ..., {server_container_url: ...})`, `transport_url`, `first_party_collection` | same thing, hand-written |
| Third-party templates (data tags of server-side hosting vendors, etc.) | a setting holding a URL on the client's own domain or a hosting vendor's domain | probable server endpoint: name the template (GTM `customTemplate`, `permissions`) and say "to confirm" |
| Meta pixel | `eventID` in `fbq('track', ...)` | deduplication key: the same event is probably also sent server to server (Conversions API). It does not say which server |
| Meta pixel templates, custom HTML | `enableParamBuilderSdk` = true, `meta-capi-param-builder`, `clientParamBuilder` | Meta's parameter builder prepares `fbc` / `fbp` for events sent server to server: a hint of a Conversions API setup, not a proof (some templates turn it on by default) |
| Tag Commander | `cact('trigger', '<event>', ...)`, hosts on `commander1.com` | Commanders Act event API and collection domain: possible server-side destinations. Seen on one real container only, to confirm |

An endpoint is typically a subdomain of the site (`sgtm.`, `metrics.`, `data.`, or a random label
such as `k7m2.`) or a hosting vendor's domain. A first-party subdomain proves nothing about what is
behind it: say "server endpoint" and what the configuration calls it.

**Map what is sent.** For each endpoint, one row per hit in the `Server-side` sheet of the workbook
(`server_side` key of the spec): platform, endpoint, tag ID, event, parameters sent (name and what
each reads: dataLayer key, cookie, DOM, constant), user-provided data, notes. Start from the
script's `server_side` entry and complete it:

- the Google tag row stands for page_view and the automatic events (enhanced measurement), plus its
  shared event settings, which travel with **every** event of that measurement ID;
- each GA4 event row: its own parameters, its user properties, ecommerce data if enabled;
- parameters that carry a consent string or a CMP state are worth naming: they show how the server
  is told about consent.

**What the web container cannot show** (write it, with the asterisk): which vendors the server
forwards to, with which transformations, and whether it honours consent. A hit that reaches the
server can be relayed to an advertising vendor whatever the browser-side blocking suggests. To
settle it: export or preview of the server container, or the vendor-side reception.

**A partial answer in real conditions.** Many server-side setups also leave vendor hits in the
browser, in two ways: a web-container tag sends the vendor's hit itself, often with an event ID the
vendor uses to deduplicate it with the server event (Meta `eid`); or the **server answers the
endpoint request with pixels for the browser to send** (`send_pixel` / `fetch` instructions,
executed by the Google tag library): Google Ads remarketing and conversions, Meta `PageView`,
Pinterest `PageVisit`, with no vendor library loaded and no matching tag in the web container.
**Verification on the live site** comes after the container audit, never instead of it: it needs a
good understanding of the container first. It serves three purposes, which decide what to test:
- **fill the blind spots** of the static reading: what server-side tags do in the browser, for a
  complete map of what leaves; consent handling coded in the page rather than in the containers;
- **validate what the container implies**: the values and the format the variables really take
  (a vendor identifier, a consent string, a list separator) must match what the conditions expect;
- **test likely problems**: a dependency that can fail (the CMP not loading because of an ad
  blocker, a tag that must fire before another), a duplicate, a hit sent before consent.
**The container decides the tests.** Its reading proves part of the behaviour alone (internal
consistency, operators, firing order, mappings) and shows what it cannot settle: the values the CMP
really publishes, what custom code and derived variables really return, what happens when consent
changes on a page, what the server does. Only the latter need a test, and a verdict "works as
intended" on them needs an observation, not the container's intent.
**When consent depends on a CMP, these checks are not optional** (with the steps below):
- compare the container's list of consent identifiers (SKILL.md, Step 5) with what the CMP
  publishes (dataLayer variables and events, its JavaScript API): unknown identifiers, a different
  format (prefix, case, separator, list vs single value);
- compute each derived consent variable on the real state: run its extracted code in the page
  against the live dataLayer, or read it in GTM Preview (Tag Assistant) when the user has access,
  which also shows which tags fired or were blocked at each event;
- check that each custom consent script produces what it should (the event it pushes and its
  values) and read the console for errors: an error in a custom HTML tag does not break the page;
- after the choice, on the same page and without reloading, replay an action (click, scroll,
  simulated form) and check that consented tags fire; after a withdrawal, that they no longer do.
**Which other tests to run is your decision**, drawn from the audit: on a server-side setup, the events
sent to the endpoint decide which actions to reproduce; whether to test granular consent choices
depends on how the consent is applied (per vendor on the server, one template for everything...).
The steps below are the toolbox, not a checklist. Two things are fixed: never submit a real form,
purchase or payment (simulate it with a `dataLayer.push` and fictitious data), and ask before any
simulation that can produce a conversion. Say in the workbook's scope block what was tested, what
was not, and why.
When a browser tool is available (Claude in Chrome), offer it once the user agrees:
1. **Watch the requests.** The extension's network reader can miss beacons and pixels: also read
   the page's resource timing (`performance.getEntriesByType('resource')`: URL, `initiatorType`,
   start time), and, to know who sent a hit, wrap `fetch`, `sendBeacon` and the image `src` setter
   to log the URL and the script at the top of the call stack (on a new page load, right after the
   navigation). Read the endpoint's response: it lists the pixels the server returns. Return
   parameter **names** and whether a value is present, never the values themselves.
2. **Start from a clean state, then test the consent states that matter.** With the user's
   agreement, delete the site's cookies and storage, then load a new page (a page still open can
   set cookies again). Cookies set by the server as HttpOnly (first-party ID) cannot be deleted by
   a script: say so. Usual states: before the choice, after a refusal (next page), after an
   acceptance (same page and next page); a single vendor accepted then withdrawn when consent is
   applied per vendor. After "accept all", read the effective state of every consent type (`gcs`,
   or the Google tag's internal state): a type still denied is traced back to its identifier in
   the consent template's mapping (SKILL.md, Step 5) before any other explanation. Read the consent state carried by each endpoint hit (`gcs`, `gcd`)
   and what the server returns in each state: a denied hit can still reach the server (Consent
   Mode advanced) with no pixel in return, and pixels may appear only once consent is given.
3. **Choose the tests, then reproduce the triggers.** Target what goes to the endpoint and what
   depends on consent; on a large container, do not try to test everything. Most triggers can be
   reproduced for real: a 404 (open a URL that does not exist), a click on a link (Ctrl+click
   opens it in a new tab, so the hits of the current page stay readable), a scroll, a page view.
   Only what would create real data (form submission, purchase, payment) is simulated.
   **Compare the CMP with the container**: list what the CMP publishes (dataLayer events and
   variables, vendor and purpose identifiers) and check that each consent condition of the
   container reads an identifier the CMP really publishes, on an event that really occurs; list
   the vendors offered to the visitor with no tag, page script or observed hit behind them.
   Services embedded as iframes (YouTube, Vimeo, maps, social posts) are often loaded through a
   facade, page by page: a declared vendor with no hit is normal there, unless a page with that
   embed was tested. Report such vendors as "possibly unused", not as a defect.
   Reproduce a trigger that sends a hit to the endpoint: page view (load a page), click, form.
   A sensitive action can be simulated with a `dataLayer.push` of the event the trigger expects
   (`gtm.formSubmit` with the real form element and its ID, `gtm.linkClick` with the URL, and
   `gtm.triggers: ''` so the compiled listener check passes), without submitting anything. To see
   whether a form field is sent, fill it with a fictitious value (`test@example.com`).
4. **Explain what you see from the code and the hits, not by guessing.** Before attributing a
   duplicate or an unexpected hit, read the custom HTML and the variables involved, and compare the
   hits' parameters (hit counter `_s`, session-start marker, custom parameters such as a consent
   list): a hit re-sent by the Google tag after a consent update carries the parameters of the
   first one, a re-fired tag carries new ones. A server-side destination (GA4 fed by the server,
   Conversions API) leaves no trace in the browser: say it is not observable, not "unknown".
5. **Warn before simulating**: a simulated event is a real production hit. The server may turn it
   into a vendor conversion (Google Ads, Meta lead...) and it lands in the analytics data. Ask
   first, simulate each event once, and give the user the time of each test so they can exclude it.
Report it in the audit workbook (SKILL.md, Step 7): tie each observation to the tag or custom
logic that explains it (a page view that is in fact a Google tag re-fired by a CMP script, for
example), give a verdict (anomaly, point to confirm, works as intended), and state the limits.
Personal data sent in clear **to the client's own endpoint** is a point of attention, not an
anomaly: the server may hash or drop it before relaying; it becomes an anomaly once seen relayed in
clear to a vendor. A verdict on consent holds only for the states tested: without a granular
test (one vendor accepted, then withdrawn), write "OK for accept all / refuse all", never that
per-vendor gating is correct. Limits:
- **incomplete by nature**: a tag can be 100% server and leave no trace in the browser, so seeing
  nothing proves nothing; a pixel returned by the server may also depend on the session (first
  page view only, for example);
- **events out of reach**: some cannot be reproduced without knowing the site or without a real
  action (purchase, payment, logged-in area); say which ones were not tested;
- **do not take a hard-coded hit for a server-side one**: a vendor hit in the browser may come from
  code in the site, not from the container. Check what sent it before attributing it: the Google
  tag library or `gtm.js` (from Google or the server domain) for the two server-side routes, a
  vendor library loaded by a tag, or an inline script / site file for hard-coded code; GTM Preview
  also shows which tag fired. A placeholder measurement ID (`G-XXXXXX`) sent to the endpoint
  only says that the browser does not send to GA4 itself: whether the server forwards to a GA4
  property, and which, is not visible. Check for direct hits to `google-analytics.com` or
  `analytics.google.com`; without any, write "no direct GA4; GA4 behind the server not
  determinable*", never "the real ID is set on the server". Also
  outside the container: a custom domain used to **load** `gtm.js` or the Google tag (visible in
  the page, not in the file) and server-to-server sends made by the site's back end.

**Event tags that depend on the Google tag.** A GA4 event tag reaches the server only through the
configuration of a Google tag that has already fired on the page (it inherits its
`server_container_url`). Check what makes that Google tag fire: if it waits for a CMP event or a
custom script, an event fired before it, or on a page where it never fires (CMP blocked by an
ad blocker, for example), goes **client-side** to Google Analytics, unless the event tag sets its
own server URL. Simpler cases are common: the event tag on an earlier trigger than the Google tag
(Page View against DOM Ready, a purchase pushed to the dataLayer above the container snippet), or
the Google tag restricted by a condition, a blocker or a consent setting that the event tag does
not have. Live, watch for any request to `google-analytics.com` or `analytics.google.com` next to
the endpoint's hits. Either way, Google receives the hit (IP address, identifiers, page URL, any user data)
without the consent filtering done on the server: it is a data-protection issue first, even
with a placeholder ID that no property collects; the lost measurement comes second.
Test it: fetch the page's HTML, remove the CMP loader script, write the result into a same-origin
iframe (`document.open()` / `write()` on a new iframe), then trigger the event inside it and watch
for a request to `google-analytics.com`. If you cannot test, write it as a point to confirm with
that test. Likewise, a Google tag used only to carry data to the server
that fires without consent (Consent Mode advanced) is a transport: judge what the server does with
denied hits, not the fact that they leave.

**Verdict vocabulary**: "Server-side tagging: YES, endpoint X receives <which hits>*" / "No server
endpoint declared in the container*" (the page or another tool may still send to one). Add a key
figure and a finding. In GTM, the Consent Mode verdict then becomes "not determinable from the
client container, server implementation detected*" for what the server relays (SKILL.md, Step 5).

## 3. User-provided data (enhanced conversions, advanced matching)

**Signatures**

| Vendor | Signature | Notes |
|---|---|---|
| Google Ads, conversion tag (`awct`) | `enableEnhancedConversion` = true, a user-data variable in the tag | enhanced conversions for web |
| Google Ads, `awud` tag | "User-provided data event" | enhanced conversions for leads; carries a user-data variable |
| Google, user-data variable (`awec`) | `mode` (MANUAL, AUTO, CODE) and the mapped fields (`email`, `phoneNumber`, name, address) | the script renders it as `user-provided data (mode=..., email=...)` with the source of each field |
| GA4 event or Google tag | a `user_data` parameter | user-provided data sent with the event; if the tag is routed to a server endpoint, it goes to the server |
| Custom HTML | `gtag('set','user_data', ...)`, `enhanced_conversion_data`, `allow_enhanced_conversions` | hand-written |
| Meta | `fbq('init', id, {em: ..., ph: ...})`, template setting "advanced matching" = true | advanced matching |
| Microsoft UET | template setting "enhanced conversion" = true, `uetq.push('set', {pid: {...}})` | enhanced conversions |
| TikTok | `ttq.identify({...})` | advanced matching |

**What to write, per tag**: which fields (email, phone, name, address), **where each is read**
(dataLayer key, DOM field, JS variable), to which vendor, and through which route (browser to vendor,
or browser to server endpoint). Points of attention:

- a field read **from the DOM** (form input) is fragile (breaks when the form changes) and can be read
  before the form is validated: flag it;
- **AUTO** mode lets Google's code look for the data in the page: say so, the advertiser does not
  control what is picked up;
- hashing: Google's own tags hash the data before sending; a hand-written pixel sends what it is
  given. Email or phone passed in clear to an advertising vendor in custom code stays the anomaly
  described in SKILL.md, Step 3;
- consent: for Google, sending user data to advertising depends on the `ad_user_data` signal of
  Consent Mode. Check that the container or the CMP sets it (Step 5), and say it is not visible when
  it is not;
- a disabled setting is information too: "enhanced conversions not enabled on the 17 conversion tags"
  is a useful line for the account manager.

## 4. Vendor consent modes other than Google's

Several vendors have their own consent API: the tag is loaded and **the vendor adapts** according
to a state the site pushes, instead of the tag being blocked. Describe each one found, **per vendor
and per platform**, as one row of the Consent sheet: mechanism, where the state comes from, default
state, what updates it and on which trigger.

| Vendor | Signature | States | What to check |
|---|---|---|---|
| Google | `gtag('consent','default'/'update', ...)`, consent templates (settings `ad_storage`, `analytics_storage`, `ad_user_data`, `ad_personalization`, `wait_for_update`) | granted / denied per signal | SKILL.md Step 5 and `gtm.md` section 7 |
| Microsoft Advertising (UET) | `uetq.push('consent','default', {ad_storage: ...})` then `'update'`; in the GTM UET template, consent settings (seen on a real container: `c_consentInheritGtm`, `c_consentUpdates`, meaning inferred from their names: confirm in the interface) | single signal `ad_storage`, granted / denied | a default must be pushed: without one, UET assumes granted in most countries. Is there an update, and on what trigger? |
| Meta pixel | `fbq('consent','revoke')` before `init`, then `fbq('consent','grant')`; `dataProcessingOptions` (Limited Data Use); in pixel templates, settings such as `consent`, `enableConsentMode`, `dpoLDU` | revoke (pixel fires held) / grant | `revoke` must run before `init`, on every page. Which tag calls `grant`, on what trigger? |
| Piano Analytics | `pa.consent.setMode('opt-in' / 'essential' / 'opt-out')`; by purpose: `pa.consent.setByPurpose`, `tp.consent.setByPurpose`; older SDKs: `pa.privacy.setMode(...)` | opt-in (full), essential (exempt measurement, restricted data), opt-out | **hybrid measurement**: essential by default, opt-in after consent. It is not "measurement without consent": name the modes and what switches them. Check that an opt-out exists (required by the exemption) |
| TikTok pixel | `ttq.holdConsent()`, `ttq.grantConsent()`, `ttq.revokeConsent()` | held / granted / revoked | which tag grants, on what trigger |
| Pinterest tag | `pintrk('setconsent', true/false)` | boolean | same |
| Microsoft Clarity | `clarity('consent', ...)` | boolean or per signal | same |
| Matomo | `requireConsent`, `requireCookieConsent`, `setConsentGiven`... | see `matomo_tag_manager.md` section 6 | see there |

LinkedIn's Insight tag has no consent API of this kind: it can only be blocked.

**Verdict vocabulary**: "<Vendor> consent mode present: default <state> (tag X), update on <event>
(tag Y)" / "<Vendor> tag present, no vendor consent mode found in the container*: blocked by
<condition>" / "... not gated and no consent mode found*". The asterisk rule of Step 5 applies: the
CMP often pushes these states itself, outside the container.

A vendor consent mode and a home-made block on the same tag is worth flagging: the block prevents
the vendor from ever receiving the denied-state signals, so the consent mode brings nothing (the
equivalent of Consent Mode Basic).

## 5. How this meets the "first consented page view" check

Same reasoning as SKILL.md, Step 5, moved onto the **update call**:

- a tag left ungated because a vendor consent mode adapts it is outside the pattern;
- then look at the tag that pushes the granted state (`grant`, `update`, `setMode('opt-in')`,
  `grantConsent`): it must fire on the CMP's choice event. If it only fires at page load, with a
  consent condition, consent given on the first page changes nothing until the next page: the
  pattern applies to that tag, with the same consequences;
- hits routed to a server endpoint follow the rule of the web tag that sends them: a Google tag
  gated on consent and fired only at page load loses the first page view for every vendor the
  server would have relayed it to.

## 6. State of the verification

- Checked against vendor or CMP documentation (November 2026): Google `server_container_url`,
  Microsoft UET `consent default/update` and its granted default, Meta `fbq('consent', ...)`, Piano
  `pa.consent.setMode` and its three modes, TikTok and Pinterest consent calls.
- Checked on real containers: `server_container_url` in a Google tag with GA4 events inheriting it,
  `user_data` + `awec` variable (MANUAL mode), `awud` tags, the UET and Meta template settings named
  above, a consent template with per-signal defaults.
- From general knowledge, not re-checked: Google Ads `transportUrl` settings, `uetq` `pid`,
  `ttq.identify`, `pa.privacy.setMode`, Clarity, Commanders Act `cact`. Treat as hints and confirm.
- Never seen in a sample: a server-side declaration through a settings variable in a real export,
  third-party data-tag templates, any Tag Commander server-side configuration.
