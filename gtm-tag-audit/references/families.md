# The six families: detail and rarer forms

SKILL.md, Step 6 gives each family's question and its common forms. This file holds the detail and
the rarer forms, under the same titles. A new case goes under the family whose question it answers.

## 1. "A CMP is in place, so consent is handled": what really blocks each tag?

### Consent identifiers: what reading settles, what the live check settles
Settle from the container: the same vendor written two ways, an operator that cannot match
(`equals` against a list), a consent condition only evaluated on events that happen before the
CMP's update event (the condition stays frozen at its first value on that page), a tag waiting for
another vendor's CMP service (a Google Ads conversion on the Meta service: it follows the visitor's
choice for Meta; the script flags it when the service is named in the condition). Leave to the live
check, never stated as a fact: when the CMP pushes its events (on every page load, before any
choice, only on a choice), whether each identifier is one the CMP really publishes (a typo such as a
doubled letter only shows there), what a custom script or a derived variable really returns, whether
the tags react to a consent change without a reload. The live check makes the consent checks listed
in `live_check.md`, console errors included.

### What the visitor is told against what runs
The gap itself is read in the container (which category a condition names); whether a condition
that reads a cookie or a computed variable works as written stays to confirm. The live check then
tests only the gaps found and what reading cannot settle (a script hard-coded in the page, a tag
that loads others, a computed condition), not every vendor. A tool run under a consent exemption
(an audience measurement set up for the CNIL exemption, for example) needs no place in the banner,
only in the privacy information: report it "to confirm" that its setup meets the exemption's
conditions.

### Didomi: obsolete variable
A container (or a custom script, or the server's filters) that reads `didomiVendorsConsent`,
`didomiVendorsRawConsent` or their variants, whose identifiers carry a prefix (`iab:`, `didomi:`,
`c:`), uses the format Didomi documents as deprecated since it added non-GDPR regulations. The
prefix, and for an IAB vendor the identifier itself, change with the regulation applied to the
visitor (an IAB vendor is `iab:<number>` under GDPR and `c:<api-id>` under a US regulation), so a
condition or a server filter can stop matching, without any error, for visitors of another region.
Flag it as "obsolete configuration (old variable), to check" (verdict "to confirm"), even when
every condition matches in the region tested, and test it in the regions that matter
(`live_check.md`, country). Recommend `didomiVendorsEnabled` (unprefixed API IDs, identical across
regulations; a vendor is listed only when it and all its required purposes are enabled), with the
server's filters updated at the same time. With unprefixed IDs, "contains `google`" also matches
`googleana-…`: match on the commas, for example the regex `(^|,)google(,|$)`. The extraction script
flags the old variable in a `Note`.

### First consented page view: tag gated on consent and evaluated only at page load
Check it on every tag, on every platform. The pattern has two parts:
1. **All** the tag's triggers are page-load moments, which happen once per page: GTM Page View
   (`gtm.js`), DOM Ready (`gtm.dom`), Window Loaded (`gtm.load`), Initialization; MTM `PageView`,
   `DomReady`, `WindowLoaded`; Tag Commander container load or DOM-ready listener.
2. The tag is **gated on consent by a condition read at that moment**: a trigger condition, a
   blocker or a scope that reads the CMP cookie or a consent variable, **or the native GTM per-tag
   setting** "Require additional consent for tag to fire" (`consent_native` in the script output).
   GTM checks that setting when the tag is triggered and does not replay the tag if consent comes
   later on the same page. It applies to any tag tied to a Consent Mode state that way.

Why it fails: on the page where the visitor answers the banner for the first time, the page-load
moment has already gone by without consent, so the tag did not fire. Giving consent does not replay
a page view: the tag stays silent until the next page. The first page view is lost, and with it the
origin of the visit (referrer, UTM parameters, click IDs such as gclid or fbclid), although the
visitor consented. A visit that consents and views a single page is never measured; the loss weighs
most on acquisition data.

Neighbouring cases:
- **Not an anomaly**: the tag also has a trigger on the event the CMP emits at the choice (dataLayer
  event, `tC.event.<cmp>` handler) with the same consent condition.
- **Google tags.** A Google tag with no consent condition at all is outside the pattern: Consent
  Mode itself adapts the tag (Advanced). A Google tag that is gated on consent and only fires at page
  load is the anomaly like any other tag: Consent Mode does not replay it. That is the usual defect
  of a Basic implementation.
- **Matomo with `requireConsent`**: a point of attention, not an anomaly. The page view is held and
  sent once `setConsentGiven` is called, so nothing is lost provided consent can be given later on
  the same page. Check which tag calls `setConsentGiven` and on what: it must be triggered by the
  CMP's choice event; if that tag is itself only evaluated at page load, the pattern applies to it.

What to write: `ANOMALY` in the tag's Notes, and one finding listing the tags concerned, what is lost
and the fix: a trigger on the CMP's consent event, with the same consent condition and a
once-per-page limit. Test: fresh session, land on a URL with UTM parameters, accept the banner and
watch whether the tag's request leaves without any navigation. Some CMPs reload the page after the
choice: the page view is then sent, but check what remains of the referrer.

- **A trigger group with a consent condition on a member.** A group fires once per page, when the
  last of its members has occurred. When a member is the CMP's "ready" event (fired once, when the CMP
  loads) with a consent condition, consent is read at that moment only: a visitor who accepts later on
  the page is never counted there, even for a conversion. The script's `Checks` line flags it. A member
  on the CMP's choice event, with no condition, is the right form: the group then waits for the choice.
  Same test as above, with the conversion done after accepting.

### Effect of each visitor choice
A tag gated on the wrong consent, or not gated, does not always leak: what each choice causes depends
on what the tag does when it fires. Write it per choice, in a short table, so that a one-line finding
is not read downstream as "fires without consent":

| What the tag does | Before any choice / after a refusal | After accepting its vendor |
|---|---|---|
| Loads the vendor's library itself (base tag, template that injects the script) | **leak**: requests and cookies without consent | sent |
| Calls a function the base tag defines (`ttq.track`, `pintrk`, `fbq('track')`, `pixie(...)`) | **nothing sent**, or an error in the console, while the base tag has not run | sent only if the base tag ran first on the page: otherwise **measurement lost** |
| Google tag or event under Advanced Consent Mode, no condition | **cookieless ping** (no cookie, no identifier) | sent with cookies |
| Google tag gated by a trigger condition (Basic) | nothing | sent, from the next trigger on |

The table states the expected effect from the code; a live check adds an "observed" column (requests
seen before the choice, after a refusal, after a partial acceptance), and the verdict follows what was
observed: a finding can move from "to fix" (leak) to "to fix" (measurement lost) or to OK between the
pre-audit and the test. A wrong-consent tag that calls a function of a base tag gated on another
category leaks only if that other category was accepted: say for which choices.

### Consent that only switches on
A consent step that only enables something (`HeatmapSessionRecording::enable`, `setConsentGiven`, a
vendor's `grant`) assumes the feature is off until then. Before judging it, find where that off state
is set: a call in the container or the page that runs before the tool (`disable`, `requireConsent`,
`revoke`), the tool's own library, or a setting of its instance that the container does not show.
Found: describe the pair (off by X, on by Y on event Z). Not found: "to confirm", with the test that
settles it; never OK, and never "to fix" from the container alone when an instance setting could
switch the feature off.

**Matomo Heatmap & Session Recording (HSR).** When a Matomo container bundles the tracker
(`bundleTracker`), it embeds matomo.js and the trackers of the plugins active on the instance. Per
Matomo's documentation, HSR then starts recording by itself, wherever a heatmap or a recording is
configured; to put it under consent, `_paq.push(['HeatmapSessionRecording::disable'])` must run before
the tracker, then `enable` on consent. A tag that only pushes `enable` holds nothing back, unless the
instance turns HSR off by default (a general setting, invisible in the container). Matomo's
documentation, citing the CNIL, puts HSR outside the consent exemption for audience measurement. The
script's `Checks` line flags a module switched on and never switched off in the container. Witness for
the live check: before any choice, the request to `plugins/HeatmapSessionRecording/configs.php` on the
instance shows the module running (it loads the heatmaps and recordings configured); HSR requests to
`matomo.php` before consent are the defect observed. Form Analytics and Media Analytics
(`enableFormAnalytics`, `enableMediaAnalytics`) collect without any tag, under the page view's consent:
describe them in the Consent sheet, and with an exemption, check they fit its conditions. A/B Testing
and Crash Analytics are switched on in the instance, not in the container.

### Rarer forms
- The CMP loads the tags itself (tarteaucitron's basic setup, a CMP template that injects scripts):
  the consent logic is in the CMP's configuration, not in the tag manager; read it there (`cmp.md`:
  where it is loaded, its configuration file, tarteaucitron's services and their traps).
- A consent condition that reads a cookie: it is evaluated when the tag is triggered and may not
  reflect a choice made on the same page.
- A tag set to fire once per page with two triggers (page load, then the CMP's choice): after the
  first, the second never fires, so a consent given on that page is never acted on there.

## 2. Google Consent Mode: Advanced or Basic, was the question asked?

### GTM: the two cases (detail in `gtm.md` section 7)
- Consent Mode signals present in the container: verdict Basic, Advanced or Mixed, with proof. A
  default in the Google tag settings counts like a default tag; say which one is used.
- No signal (Consent Mode probably handled by the CMP): two scenarios to state, with asterisk.
  Google tags not subject to consent: consent management defect OR Consent Mode Basic. Google tags
  subject to consent: consent handled the old way OR Consent Mode Advanced.
- Server-side detected: not determinable from the client container*.

### CMP template mapping
A CMP template that drives Consent Mode holds a mapping: each Google consent type (`ad_storage`,
`analytics_storage`, `ad_user_data`, `ad_personalization`...) is tied to a CMP vendor, category or
purpose, in the tag's parameters or in the template code. Read it and check each identifier is one
the CMP really publishes, and fits the type's purpose. A type tied to an identifier the CMP does not
publish (or to nothing) stays denied whatever the visitor chooses: name the tags that depend on it
(GA4, Clarity, Google Ads features...).

### Rarer forms
- **Several defaults on one page**: two tags of the container, or two containers, set a Consent Mode
  default. The state is shared by the page, so the one that applies depends on order and regions (the
  script flags several defaults in one container and prints the values a custom HTML default sets).
  Say which values each sets; the first hits' `gcs` settles it.
- **The update and the Google tag on the same event**, with no priority or tag sequencing: the Google
  tag can fire with the default state. Compare their triggers and priorities.
- **Reading `gcs`** (live check): `G1` then one digit for `ad_storage` and one for
  `analytics_storage`, 1 granted and 0 denied (`G100` both denied, `G111` both granted, `G110` ads
  granted and analytics denied). Google does not document this format: say so when a verdict rests on
  it, and confirm with `gcd` and the requests that follow.

### Other vendors' consent modes
Microsoft Advertising (UET consent mode), Meta (`fbq('consent', ...)`, Limited Data Use), Piano
Analytics (opt-in / essential / opt-out modes, the "hybrid measurement"), TikTok, Pinterest, Clarity
have their own consent API, where the tag stays loaded and the vendor adapts. For each tag of these
vendors, on every platform, say whether such a mode is used (`signals.consent_api`), its default
state, and which tag updates it on which trigger: one row per vendor in the Consent sheet.
Signatures, states and what to check: `server_side_user_data_consent_apis.md` section 4.

## 3. Scattered tags and duplicates

### What a source loads: Universal Analytics and its connected GA4
A Universal Analytics property can carry connected site tags: on each page, `analytics.js` (or a
`gtag.js` with a `UA-` ID) loads `gtag/js?id=G-…&cx=c`, and that GA4 then sends its own hits. Google
stopped processing Universal Analytics in 2023-2024 and documents nothing about what the browser
still does since; in an audit of December 2026, `analytics.js` was still served and still loaded its
connected GA4. So, for any Universal Analytics still loaded (container, page, CMP service):
- in the code, note what loads `analytics.js` and under which consent line;
- on the site, search the record for a `gtag/js?id=G-…&cx=c` request whose initiator is
  `analytics.js`, then the GA4 hits that follow; without a live check, say the connected GA4 is
  possible and how to see it;
- **ID absent from the container**: a GA4 nobody sees, a scattered source;
- **same ID as the container's**: two consent routes to one GA4 (family 1: what the banner line
  says against what runs) and, depending on the choice, duplicates or inflated counts (seen:
  `first_visit` and `session_start` sent again on each page for a visitor who accepted only the
  Universal Analytics line). Test each banner line accepted alone;
- the "to decide" on removing it names what the removal cuts (that GA4, for visitors who accept
  only that line), never "nothing" before the `cx=c` request was searched for.
A `__gas` variable without `__ua` tag, and paused `__ua` tags, are leftovers to clean up ("to watch").

### Conversions defined in an ad platform's interface
Most ad platforms (Google Ads, Meta, TikTok, LinkedIn, Microsoft Ads, Pinterest) let the advertiser
define conversions in their own interface, from what the base tag already sends (a page view on a URL,
a standard event): those conversions exist nowhere in the code. For each platform, list the signals sent
that can carry them (page views with their URLs, standard events) and write the limit: "conversions
defined in the platform possible, to check in its interface". Google Ads: such conversions show in the
client code only when the container uses the recent Google tag features (destination settings, the
conditions of conversions defined in Google Ads), never in the export of the version. It is a scattered
source of conversions (one tracking split between the tag manager and an interface), "to watch".

### Rarer forms
- A vendor's tag loaded by a chat or CMS plugin rather than the tag manager; a Google tag loaded by a
  CMS module (Drupal `google_tag`: `drupalSettings.gtag.tagId`; WordPress Site Kit): same ID as the
  container's, a duplicate; another ID, a scattered source. A pre-audit without the page misses it:
  say so in the limits.
- **A page view sent twice**: a Google tag that sends its own page view (no `send_page_view: false`)
  and a GA4 event tag sending `page_view` to the same ID on the same page load (the script flags it);
  on a single-page application, a custom HTML tag sending a page view on `gtm.historyChange` while the
  tool already counts those navigations (the Google tag's enhanced measurement with history events,
  a Meta Pixel template with `disablePushState` false). A duplicate, "to fix".
- A container kept on the page with no active tag: still a source that loads before consent for
  nothing; keeping or removing it is a "to decide".
- A third-party platform's own container (ticketing, white-label shop) loaded on every page next to
  the client's, with its own data layer: a source of its own, out of the client's reach. "To watch";
  compare duplicated vendors, the consent state they share (Consent Mode is common to the page) and
  events pushed into the other's data layer; the action goes to the platform.
- The CMP loaded twice (hard-coded and by a tag) is a duplicate; a vendor script loaded hard-coded and
  by the CMP after acceptance bypasses consent through its first copy (family 1): `cmp.md` section 1.

## 4. Server-side: tags that reach Google (or a vendor) instead of the server

### Server-bound GA4 event tags that can fire before the Google tag that routes them
Scope: a Google tag that sends to the server-side endpoint (`server_container_url` or
`transport_url`), and the GA4 event tags with the same measurement ID, which have no server URL of
their own and reach the endpoint only by inheriting that Google tag's configuration, so only if it
has already fired on the page. Compare the triggers and conditions of each such event tag with that
Google tag's. The event can fire first when it fires on an earlier trigger than the Google tag (Page
View against DOM Ready, Window Loaded, a consent event or a custom script; a dataLayer event pushed
above the container snippet, processed before even the Page View trigger); when the Google tag has a
condition, a blocker or a consent setting the event tag lacks (some pages, refused consent); when no
tag sequencing orders them; when the event tag's condition reads a variable that a utility tag sets,
at a time that variable can still be unset (before the utility tag runs, or never, if the CMP it
waits for is blocked by the visitor). The event then goes client-side, straight to Google Analytics.
`ANOMALY` when the container alone shows the event can fire first, point to confirm otherwise;
method and test in `server_side_user_data_consent_apis.md` section 2.

### Unset variables
GTM compares an unset Data Layer variable as the text "undefined": "matches RegEx `.+`", "does not
equal ''" or "contains" a letter of "undefined" are true for it (`gtm.md`, Unset variables). Fix: a
default value (empty) on the variable, or a condition that excludes `undefined`.

## 5. Variable scope: what a value holds when the tag reads it

### On the page: values that outlive their push
GTM copies each pushed key into its data model and keeps it until a later push overwrites it or the
page reloads; objects and arrays are merged key by key (Version 2 Data Layer variables read that
merged model). A key some pushes leave out on purpose (`product` only when `solution_type` is
"Software") therefore keeps its last value on a later push without it. That only matters when the
event can come back on the same page: a form cleared after success without a reload, single-page
navigation, a multi-step form, repeated add-to-cart or list views. Verified on a real container: a
second `form_submit` without `product` read the first one's `product`; a reload cleared it.
- Signal: a tag on such an event reads a Data Layer variable whose key the site pushes only under a
  condition; or an ecommerce event pushed without clearing the previous `ecommerce` object first
  (Google's guide pushes `{ecommerce: null}` before each one: otherwise `items` from a list view can
  merge into a later event).
- Verdict: "to confirm" from the container alone (it cannot see the pushes); "to fix" when the site
  code shows both the conditional key and the repeat without a reload.
- Fixes: the site pushes the key with `undefined` (or `null`) when it does not apply, if the spec
  allows it; or a variable that returns the key only when the key that drives it says so (`product`
  only when `solution_type` is "Software"); `{ecommerce: null}` before each ecommerce push. A default
  value on the variable does not help: it applies only while the key has never been pushed on the page.
- Other tools: Matomo Tag Manager's data layer keeps each pushed key the same way (an object pushed
  again replaces the old one, no merge); Tag Commander reads `tc_vars`, a global object, as it
  stands when the tag runs: it keeps whatever the site last wrote there.
- Event tags inherit the shared parameters of the Google tag as they stood at its last firing: the
  same question, asked of the transport (next sections).

### On the server: no page scope

### The two consent lists
A common pattern carries two consent lists, each answering its own need:
- **an update list** (only the vendors added by the latest change). The server has no page scope:
  it cannot know which vendors already got this page's view. When the page view is re-sent after
  each new consent, the update list tells it which vendors are new, so none receives the same page
  view twice;
- **a cumulative list** (every vendor accepted so far on the page): the visitor's full consent at the
  time of the hit, which the server needs to decide any event or conversion.
An event carries both, with their current values: no ambiguity. With one list missing, the need it
answers is not met, and that is a finding ("to confirm", with the reason): with the cumulative list
alone, each re-sent page view looks the same to the server for vendors that already had it, and page
views can be duplicated; with the update list alone, an event or conversion carries only the latest
change, not the full consent at that time. How the server uses the parameters is not visible: write
the client-side content as established and the server-side use as likely. A behaviour that still
looks ambiguous after this reading is a lead for the live check: change the consent several times on
the same page and check that no vendor receives the same page view twice (`live_check.md`, step 3).

### Seen from the server container
In the server container's export, the lists are read by blocking triggers (an event data variable on the
list, "does not contain <vendor>"). Check each vendor's tags: its page view tag must read the update list,
its event and conversion tags the cumulative list. A page view tag that reads the cumulative list, or no list
while another tag of the container reads the update one (a Google Ads remarketing tag without a filter next
to a filtered vendor page view), sends the same page view again on each new consent: "to confirm" in the
server preview (accept A, then B on the same page, count A's page views).

### Several page views per page can be intended
A custom script may re-send the page view each time new vendors are accepted on the page, with the
list of newly accepted vendors as a parameter, so that the server forwards one page view to each
newly consented vendor. Before calling it a duplicate, read the custom HTML that triggers it: if its
intent is this per-vendor routing, it is not a defect; at most "to confirm" that no destination
receives the same page view twice (server preview).

### A page reload triggered by a utility tag
A reload on a consent withdrawal is a real page load: the new page view it sends is not a duplicate
in itself. Read the code that triggers it and check three things, in the container then in the live
check: it fires only on the intended change (a withdrawal, not every consent change, not before any
choice); it cannot loop (the reload brings the CMP and the script back: one reload per withdrawal at
most); the new page view carries only the vendors still accepted. If all three hold, describe it as
consistent, without a finding. If one fails, it is a finding, "to fix" when the container or a test
proves it. Side effects outside the consent logic are "to watch", not hidden: an extra page view in
tools that do not depend on the consent change (a measurement exempted from consent, for example), a
form being filled in lost by the reload.

## 6. Configuration errors the container proves

### Native form or click triggers on embedded forms
A native form-submission or click trigger listens to the page's own document only: a form shown in
an iframe (HubSpot, Typeform, many CRM forms, even same-origin) is never seen. What works is a custom
event pushed by a listener (a custom HTML tag, or the site's code, catching the form's message). On
the site, check whether the targeted form is in an iframe. A listener tag passes its own trigger and
consent condition on to every conversion that relies on its event: read them as part of each of
those tags.

### Matomo Tag Manager blockers that last or come too late
In MTM a met blocker keeps the tag blocked until the page is reloaded, and cannot undo a tag that
already fired (`matomo_tag_manager.md` section 8). Two common forms, both `ANOMALY`: a blocker on a
frequent event (a click on a `no-track` class) that silences an event tag for the rest of the
page, and a blocker on a click or a later event attached to a tag fired on the page view, which
never stops it. The usual intent is a per-event exclusion: recommend a condition on the firing
trigger instead.

### Settings left from testing, purchases that cannot be counted right
- `debug_mode` true in a published Google tag or GA4 event tag: all its hits are marked as debug
  traffic (DebugView), which the "Developer traffic" data filter can remove from reports. `ANOMALY`.
- A purchase that cannot be deduplicated or valued: a GA4 `purchase` without `transaction_id`, a value
  sent without `currency`, a Google Ads conversion reading a purchase value with no order ID (the
  script flags these when the tag sets its own parameters; with ecommerce data read from the data layer
  or a settings variable, check the page's push). A reloaded confirmation page then counts twice.
  `ANOMALY` when the container proves it, "to confirm" when the value comes from the page.

### A JavaScript variable that classifies URLs
A Custom JavaScript variable (MTM `CustomJsFunction`) that turns URLs into page groups tests its
expressions in order and returns the first that matches: read the order (a broad pattern placed
before a narrow one swallows it) and the escapes (in a JavaScript string, `"\a"` is just `a`, so
`"\.php"` written as `".php"` matches any character). Check a few real URLs against it by hand; the
result feeds every report built on those groups.

### Blockers, IDs and hosts the script reads from the conditions
- A blocker that covers its trigger (same event or every event, its conditions among the trigger's):
  the tag never fires. A blocker on another event than every trigger of its tag (`gtm.click` against
  `gtm.linkClick`, `gtm.dom` against `gtm.js`) never applies: GTM only applies an exception that
  fires on the same event, so whatever it meant to hold back goes through. Both `ANOMALY`.
- A placeholder ID (`YOUR_TAG_ID`, `G-XXXXXX` of the wrong length, letters in a Google Ads ID):
  without a server container, the hits reach no account (`ANOMALY`); with one, a placeholder
  measurement ID is normal when the server maps it to the real ID (a `Note`; check the server side).
- Firing conditions on a test host (preprod, staging, recette): the tag sends test traffic, with
  the production IDs unless the site sets others; "to watch" by default, "to fix" when those tags
  send to the production accounts (their IDs are literal) and nothing keeps that traffic out.
- Variables no tag, condition or other variable uses (client code; the export lists them too):
  leftovers, "to watch" (family 3). Built-in variables are left out: they are compiled when enabled.

### Several IDs of one vendor
Two Google Ads conversion IDs, two Meta pixels, two GA4 measurement IDs: often intended (an old and a
new account, agency and client accounts, a brand and a group property). "To watch", with the question to
the client (which account is live, who reads the other); `ANOMALY` only when two IDs receive the same
conversion in one account (counted twice) or when one ID is a placeholder. Name the tags of each ID.

### Domains where Google sees the container
When the user has the list of domains where Google detects the container (Tag Diagnostics in GTM, or
the Google tag's "domains" list), compare it with the hosts named in conditions and conversions:
conversions aimed at a host where the container is never seen never fire; a container seen on a domain
nobody expects (a third-party site, a copy of the site, a preproduction open to the web) is "to watch",
and test traffic on production IDs follows the test-host rule above.

### Conditions that look impossible
A condition on a variable that reads the page (JavaScript, DOM element, cookie) depends on the site:
its result is never proven by the container, even when the code looks as if it can never match; a
variable reading an unusual attribute may be specific to the client's environment. Write it "to
confirm", not `ANOMALY`.
