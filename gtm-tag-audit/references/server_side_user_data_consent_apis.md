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
  hits routed to it (event name, parameters, user-provided data, ecommerce);
- for a GTM server container export, `clients` and `transformations` at the root and, per tag,
  `transformations`: a parameter the web container sends may never reach a server tag, because a
  transformation removes it (`references/gtm.md` section 3).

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
such as `x7q4.`) or a hosting vendor's domain. A first-party subdomain proves nothing about what is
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
The method of that check (when, what to test, how, how to report it) is in `references/live_check.md`.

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
that test. Likewise, a Google tag used only to carry data to the server is a transport, whether it fires
without consent or only once some vendor (any vendor) is accepted: it needs no consent gating of
its own, so judge what the server does with each hit, not the fact that it leaves (SKILL.md,
Step 6, families 4 and 5). A server container handles each request on its own, with no page scope: judge each
parameter by what one hit carries on its own. The same holds for a page view re-sent on each new consent with the newly accepted
vendors as a parameter: one page view per vendor, by design.

**Verdict vocabulary**: "Server-side tagging: YES, endpoint X receives <which hits>*" / "No server
endpoint declared in the container*" (the page or another tool may still send to one). Add a key
figure and a finding. In GTM, the Consent Mode verdict then becomes "not determinable from the
client container, server implementation detected*" for what the server relays (SKILL.md, Step 6, family 2).

## 2b. Reading a server container (export)

What the web container sends is only half of server-side tagging. When the server container's export is
available, read it as its own container, then confront the two. The script recognises it
(`usageContext: SERVER`): `Client` and `Transfo.` lines, server tags' signals, unused elements, no
`Gtag set.` line.

- **Clients and triggers.** A client (the GA4 client, `gaaw_client`) claims each incoming request and
  turns it into event data. Server triggers fire on that data: almost always the client's name and the
  event name (`{{Client Name}}`, `{{Event Name}}`), shown as "custom (server)"; the built-in "All Pages"
  fires on `page_view` events from any client. A tag whose trigger names no client fires on every
  client's events.
- **Transformations** decide what each tag receives: read them with the tags they touch before judging
  what a tag sends (`references/gtm.md` section 3).
- **What each tag sends.** Google's own server tags (`sgtmgaaw`, `sgtmadsct`, `sgtmadsremarket`, `sgtmawud`,
  `sgtmadscl`) follow Google's behaviour. A vendor template (conversions API) does what its code says: the
  script reads its permissions and code for the addresses it calls (`sendHttpRequest`), the IP and user
  agent it forwards (`ip_override`, `user_agent`), the user data it reads (`user_data`), a pixel it returns
  for the browser to call (`sendPixelFromBrowser`, the one part a live check sees) and the cookies it sets
  (`setCookie`, with their names). A cookie set by the server (FPID, `_fbp`, a click ID) is a tracker like
  any other: consent applies to it.
- **Consent on the server.** Google's own tags follow the Consent Mode state carried by each hit (set on
  the web side). Other vendors' tags are usually gated by blocking triggers that read a consent list sent
  as a parameter (an event data variable): the script lists them under `Consent`. Check, per tag, which list
  it reads: a page view tag reads the update list (otherwise a vendor can receive the same page view
  twice), an event or conversion the cumulative list (family 5, `families.md` section 5, on the server).
- **Variables.** A GA4 custom parameter arrives in the event data under its own name; a query parameter
  variable (`qp`) of that name probably stays empty, since the request carries it as `ep.<name>`: read
  such parameters with an event data variable (`ed`), and confirm in the server preview*.
- **Monitoring tags** of hosting vendors (logs written to BigQuery or sent to an address set in their
  settings) are destinations too: say what they store, user agent and identifiers included.
- **Leftovers.** The script lists triggers, variables and templates that nothing uses (`Check` "unused
  elements"): family 3, restes, "to watch".
- **Confront the two containers.** One row per incoming hit (from the web container's `server_side` map:
  event, parameters, consent lists, user data) and per outgoing request (tag, destination, what it sends,
  what decides whether it leaves) in the Server-side sheet, with `direction`, `destination` and `consent`
  (SKILL.md, Step 8). An incoming parameter that no server tag reads, or a key a tag reads that no hit
  carries, is a finding to confirm in the server preview. What the server sends is server to server: read
  in the export, observed only in the server preview (section 3, "follow each piece of user data").

## 2c. API versions written in a template

A conversion API template (Meta, LinkedIn, TikTok, Pinterest, Snap...) calls a version of the vendor's API that
is often written in its code. The vendor retires its versions on its own calendar: a container that never
changes can stop sending, and nothing shows it outside the server preview (the vendor's response) or the
vendor's own dashboard. Real case behind this section: a LinkedIn template sending a version LinkedIn had
retired; every conversion was refused with an error saying the version does not exist.

**What the script gives (exports).** A `Note` lists, per template, the vendor, where the version is written
(URL path, `LinkedIn-Version` header, a version constant joined to the vendor's host) and the tags that use
it; the view keeps them in `meta.custom_templates[].api_versions` and in each tag's `api_versions` (a version
taken from a tag field is read in that tag's settings). A `Check` flags a LinkedIn version 12 months or more
older than the export date in a template used by an active tag. The client code of a web container is not
scanned.

**Method.** For each version: (1) the vendor's current list, read at audit time, with its reading date in the
finding; (2) which tags really call the API: a template can have modes that do not (a page-view mode that
only sets a cookie); (3) whether the version is written in the code (only a template update changes it) or
taken from a tag field.

**Verdicts.**
- Retired, in a template used by an active tag that calls the API: "to fix". The container and the vendor's
  dated list prove it; "(observed)" when the error was seen in the server preview. Action: update the template
  (or the field), then check the vendor's response in the server preview.
- Retired, in a template used by no tag: a leftover, "to watch" (SKILL.md, family 3): remove it, or update it
  before any tag uses it.
- Supported, with a known retirement date: "to watch", with the date.
- No public calendar found: "to confirm" (ask the vendor), inside the same finding.
One finding for all the versions of a container, unless one of them is "to fix".

**Vendor facts** (official pages read on 2026-12-21; read them again at audit time, dates move):
- LinkedIn: a new Marketing API version every month (`YYYYMM`, sent in the `LinkedIn-Version` header), each
  supported for at least one year; a call with a sunset version gets an error response (LinkedIn Marketing API
  Versioning, learn.microsoft.com/linkedin/marketing/versioning; retirement dates in "Recent Marketing API
  Changes", learn.microsoft.com/linkedin/marketing/integrations/recent-changes: 202510 on 2026-10-15, 202511 on
  2026-11-16).
- Meta: the Conversions API follows the Graph API schedule, each version supported for at least two years, an
  exception that holds for the Conversions API only (Meta, Conversions API, "Using the API",
  developers.facebook.com/docs/marketing-api/conversions-api/using-the-api). Expiry dates are in the Graph API
  versions table (developers.facebook.com/docs/graph-api/changelog/versions), not in the Marketing API one.
- TikTok Events API (`open_api/v1.3`), Pinterest (`v5`), Snap (`v3`): current on 2026-12-21, no retirement date
  published; TikTok's calendar could not be read without a browser.

## 3. User-provided data (enhanced conversions, advanced matching)

**Signatures**

| Vendor | Signature | Notes |
|---|---|---|
| Google Ads, conversion tag (`awct`) | `enableEnhancedConversion` = true, a user-data variable in the tag | enhanced conversions for web |
| Google Ads, `awud` tag | "User-provided data event" | enhanced conversions for leads; carries a user-data variable |
| Google, user-data variable (`awec`) | `mode` (MANUAL, AUTO, CODE) and the mapped fields (`email`, `phoneNumber`, name, address) | the script renders it as `user-provided data (mode=..., email=...)` with the source of each field |
| GA4 event or Google tag | a `user_data` parameter | user-provided data sent with the event; if the tag is routed to a server endpoint, it goes to the server. Passed as a plain parameter of a GA4 event tag, it was observed in clear in the request (`ep.user_data.email`, two live checks, 2026-12-22): its form on the network is to observe, not to assume hashed |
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
- hashing: Google's tags hash the data they handle as user-provided data (the user-provided data
  variable, `gtag('set','user_data', ...)`) before sending; a `user_data` passed as a plain event
  parameter is not covered by that (observed in clear, see the table), and a hand-written pixel sends
  what it is given. Write "hashed" only from the request seen (a 64-hex value) or from that setting. Email or phone passed in clear to an advertising vendor in custom code stays the anomaly
  described in SKILL.md, Step 3;
- consent: for Google, sending user data to advertising depends on the `ad_user_data` signal of
  Consent Mode. Check that the container or the CMP sets it (SKILL.md, Step 6, family 2), and say it is not visible when
  it is not;
- a disabled setting is information too: "enhanced conversions not enabled on the 17 conversion tags"
  is a useful line for the account manager;
- personal data sent as a plain event parameter or user property (an e-mail read in a form field and sent
  as a GA4 user property) is not user-provided data: no enhanced conversions come from it, it travels in
  clear, and personal data in GA4 is against Google's terms. The script flags it under `User data`
  ("sends '...' as a user property").

**Follow each piece of user data end to end.** "The e-mail is sent" is not a finding: two real audits
needed a second reading and tests to establish its form and route. For each flow (usually the e-mail of a
form), write one line per step, and say at each step whether it was **read** (code, container, export) or
**observed** (live check, server preview):

| Step | What to establish | Where |
|---|---|---|
| 1. The page | what the site provides: key and form (`email` in clear, or a 64-hex SHA-256 value), and when (on submit, on the confirmation page) | page code, live dataLayer |
| 2. The web container | how it is read: user-provided data variable (`awec`: mode, field), event parameter or user property (variable DOM, dataLayer, JavaScript), custom code | view: `User data` lines, `event_parameters` |
| 3. The hit | where it goes (vendor, or server endpoint) and in which form (a GA4 user property travels as `up.<name>`, an event parameter as `ep.<name>`) | view `server_side`; the request in a live check |
| 4. The server | the client that receives it, the transformations that remove it for some tags (`Transfo.` lines), the tags that read it and through which variable (a `Check` names a tag that reads a key removed for it) | server export (`references/gtm.md` section 3); server preview |
| 5. The vendors | what each server tag sends, hashed or not (a vendor template does what its code says; a Google server tag hashes what it receives as user-provided data) | template code; vendor interface; server preview |

Steps 4 and 5 are server to server: never visible from the browser, so "read" unless a server preview
was seen. A step that cannot be read or observed is written as such, with what would settle it, rather
than filled from the steps around it.

## 4. Vendor consent modes other than Google's

Several vendors have their own consent API: the tag is loaded and **the vendor adapts** according
to a state the site pushes, instead of the tag being blocked. Describe each one found, **per vendor
and per platform**, as one row of the Consent sheet: mechanism, where the state comes from, default
state, what updates it and on which trigger.

| Vendor | Signature | States | What to check |
|---|---|---|---|
| Google | `gtag('consent','default'/'update', ...)`, consent templates (settings `ad_storage`, `analytics_storage`, `ad_user_data`, `ad_personalization`, `wait_for_update`) | granted / denied per signal | SKILL.md Step 6, family 2, and `gtm.md` section 7 |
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
<condition>" / "... not gated and no consent mode found*". The asterisk rule of SKILL.md, Step 5 applies: the
CMP often pushes these states itself, outside the container.

A vendor consent mode and a home-made block on the same tag is worth flagging: the block prevents
the vendor from ever receiving the denied-state signals, so the consent mode brings nothing (the
equivalent of Consent Mode Basic).

## 5. How this meets the "first consented page view" check

Same reasoning as SKILL.md, Step 6, family 2, moved onto the **update call**:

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
