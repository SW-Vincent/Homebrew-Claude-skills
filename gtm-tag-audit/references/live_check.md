# Verification on the live site

Read this after the container audit, when the user agrees to a check on the live site. Server-side
specifics (hybrid hits, pixels returned by the server, event tags that depend on the Google tag) are
in `references/server_side_user_data_consent_apis.md` section 2.

## Choose the browser

Two browsers can run the check. Offer only those available here: Claude in Chrome needs its tools in
the session (loaded, or listed as deferred and loadable through tool search); Playwright needs a shell whose network reaches every domain (a refused request to the
site means it does not) and Playwright with Chrome installed (`python3 -c "import playwright"`).
When both are available, ask the user which one, in their language, in a few lines like these:

> For the check on the site, two options:
> - **Chrome (your browser)**: your real IP and country, your sign-ins (GTM Preview), what you see
>   on screen. Slower, one session at a time, cookies to clear between tests, and its network
>   reader misses some requests.
> - **Playwright (headless Chrome in the cloud)**: a clean session per test, tests in parallel,
>   every request, response and server-set cookie recorded in full. But the cloud IP may be in
>   another country (checked first; with Didomi the country can be forced), none of your
>   sign-ins, and some sites or tools behave differently with an automated browser.
> Which one?

If only one is available, say which and why in one line, and go on once the user agrees. The method
below holds for both; what is specific to Chrome is marked (Chrome), and Playwright has its own
section at the end.

## Method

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
- compare the container's list of consent identifiers (SKILL.md, Step 6, family 1) with what the CMP
  publishes (dataLayer variables and events, its JavaScript API): unknown identifiers, a different
  format (prefix, case, separator, list vs single value);
- compute each derived consent variable on the real state: run its extracted code in the page
  against the live dataLayer, or read it in GTM Preview (Tag Assistant) when the user has access,
  which also shows which tags fired or were blocked at each event;
- check that each custom consent script produces what it should (the event it pushes and its
  values) and read the console for errors: an error in a custom HTML tag does not break the page;
- on a page with a Content-Security-Policy (`references/csp.md`), read the violations in the console
  ("Refused to load / connect / frame") at each step: one that hits a destination of the container
  under an enforced policy is "to fix (observed)", naming the tag, the host and the directive;
- after the choice, on the same page and without reloading, replay an action (click, scroll,
  simulated form) and check that consented tags fire; after a withdrawal, that they no longer do;
- **CMP blocked** (a known case, always tested): load a page with the CMP's script blocked, as a
  cookie-banner blocker or a CDN outage would, drop every request to vendors and analytics, then
  push the events that reach the endpoint (form, click) with fictitious data, and watch for a
  direct hit to Google or a vendor. Blocking logic that waits for the CMP often lets tags through
  when the CMP never answers (a variable left unset compares as "undefined", a fallback such as
  an "exempted" state). With Playwright: `--block-cmp` plus `--drop-hosts` and `--action-js`.
**Which other tests to run is your decision**, drawn from the audit: on a server-side setup, the events
sent to the endpoint decide which actions to reproduce; whether to test granular consent choices
depends on how the consent is applied (per vendor on the server, one template for everything...).
The steps below are the toolbox, not a checklist. Two things are fixed: never submit a real form,
purchase or payment (simulate it with a `dataLayer.push` and fictitious data), and ask before any
simulation that can produce a conversion. Say in the workbook's scope block what was tested, what
was not, and why.
The steps, for both browsers:
1. **Watch the requests.** (Chrome) The extension's network reader can miss beacons and pixels: also read
   the page's resource timing (`performance.getEntriesByType('resource')`: URL, `initiatorType`,
   start time), and, to know who sent a hit, wrap `fetch`, `sendBeacon` and the image `src` setter
   to log the URL and the script at the top of the call stack (on a new page load, right after the
   navigation). Read the endpoint's response: it lists the pixels the server returns. Return
   parameter **names** and whether a value is present, never the values themselves. The browser
   tool may refuse to return text that looks like a query string or a cookie: return names and
   short flags only, and for a long output write it into a full-screen overlay in the page and
   read it with the page-text tool.
   **Check that each tag manager really runs** before concluding it does not load or sends nothing:
   `gtm.start` in the dataLayer and `window.google_tag_manager` for GTM, `window.MatomoTagManager`
   for MTM, `window.tC` for Tag Commander. A content blocker or a VPN's DNS filter in the test browser
   stops the loader or the vendors' requests (`ERR_NAME_NOT_RESOLVED`, `ERR_BLOCKED_BY_CLIENT`) while
   a `fetch` of the same file still succeeds: that proves nothing. Seen twice in the user's own
   Chrome: say it in the limits and test from another browser or Playwright.
   **Look at what each source loads**: the initiator of every library request, in particular a
   `gtag/js?id=G-…&cx=c` launched by `analytics.js` (a Universal Analytics property loading its
   connected GA4, `families.md` family 3). When two banner lines lead to the same tool, accept each
   line alone.
   **Mind where the test browser exits.** A cloud or VPN browser often exits in the United States:
   a CMP set for European visitors may then show no banner and let every tag run (seen with Didomi:
   hits sent with no click). Force the country when the CMP allows it (Didomi:
   `didomiConfig.user.country`, set before its loader), test from a European exit, or say in the
   limits that the banner was not shown and why;
   never record "no banner" or "sent before consent" from such a run as a finding.
2. **Start from a clean state, then test the consent states that matter.** (Playwright: each run
   is already a fresh session.) (Chrome) With the user's agreement, delete the site's cookies and storage, then load a new page (a page still open can
   set cookies again). Cookies set by the server as HttpOnly (first-party ID) cannot be deleted by
   a script: say so. Usual states: before the choice, after a refusal (next page), after an
   acceptance (same page and next page); a category alone (statistics only, marketing only) only
   to confirm a gap found between the banner and the containers, or what reading cannot settle
   (SKILL.md, Step 6, family 1), not for every vendor; a single vendor accepted then withdrawn when consent
   is applied per vendor. Basic or Advanced is judged on the states before the choice and after a
   refusal, per product, never on "accept all". A Google tag gated on another category than its
   product's is such a gap: it can fire with its consent type denied, an Advanced behaviour of
   that tag alone that only the partial choice shows (an ads conversion sent with `ad_storage`
   denied, for example). On a server-side setup, the Google tag that carries the hits to
   the endpoint is a transport (SKILL.md, Step 6, family 4): do not label it Basic or Advanced, and never
   report a hit that reaches the endpoint in a denied state, or after a choice unrelated to Google,
   as a defect. Judge what the server relays in each state. A Consent Mode update before
   any choice may come from the CMP's own integration pushing the denied state at start: it is not
   a choice. After "accept all", read the effective state of every consent type (`gcs`,
   or the Google tag's internal state): a type still denied is traced back to its identifier in
   the consent template's mapping (SKILL.md, Step 6, family 2) before any other explanation. Read the consent state carried by each endpoint hit (`gcs`, `gcd`)
   and what the server returns in each state: a denied hit can still reach the server (Consent
   Mode advanced) with no pixel in return, and pixels may appear only once consent is given.
3. **Choose the tests, then reproduce the triggers.** Target what goes to the endpoint and what
   depends on consent, and what still looks ambiguous after reading the utility tags (SKILL.md,
   Step 6, family 5): for page views re-sent per vendor, accept vendors in two successive choices on the
   same page and read, for each hit, the consent lists it carries and its page load ID (`_p`):
   each vendor must appear in the update list of one hit only; on a large container, do not try to test every tag: test every finding "to confirm" that the
   browser can settle (SKILL.md, Step 7), not every trigger. Most triggers can be
   reproduced for real: a 404 (open a URL that does not exist), a click on a link (Ctrl+click
   opens it in a new tab, so the hits of the current page stay readable), a scroll, a page view.
   Only what would create real data (form submission, purchase, payment) is simulated.
   **Compare the CMP with the container**: list what the CMP publishes (Didomi: the vendors of the
   notice are the union of `didomiVendorsEnabled`, `didomiVendorsDisabled` and
   `didomiVendorsUnknown` in a `didomi-consent` event, not `Didomi.getVendors()`, which returns the
   whole catalogue) (dataLayer events and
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
   Tie every vendor request to the script that loaded it (initiator, script tag, loader
   attribute). A vendor absent or paused in the containers but seen on the site is loaded
   elsewhere, often by another tool (a marketing automation script loading its ad pixels, a chat
   or CMS plugin): report it as a scattered tag pushed by another solution, with the consent it
   really follows.
5. **Never let a test hit reach the client's server without the user's agreement.** On a
   server-side setup, a page view or a simulated event sent to the endpoint becomes real hits:
   the server relays them to the vendors (Google Ads, Meta, LinkedIn conversions...), with the
   test e-mail or test click IDs. Intercept every request to the endpoint except the scripts it
   serves: the endpoint often sits behind masked paths (a random path on the client's domain, a
   service-worker iframe `/_/service_worker/.../sw_iframe.html`), so a rule on the usual paths
   (`/g/collect`) misses them; intercept by host and resource type, not by path. A service worker
   sends requests that no page-level interception sees: block service workers during the test.
   With Playwright, `--server-host <endpoint host>` does all of this and lists every request it
   intercepted. To see what the server does with a hit (what it relays, the pixels it returns),
   ask the user first, note the time, then rerun with `--allow-server-hits`: the summary lists
   the calls the server asked the browser to make (the `send_pixel` and `fetch` lines of its
   answer, kept as `server_commands` in the JSON); what it sends server to server stays
   invisible. List those runs as test hits "to exclude".
6. **Warn before simulating**: a simulated event is a real production hit. The server may turn it
   into a vendor conversion (Google Ads, Meta lead...) and it lands in the analytics data. Ask
   first, simulate each event once, and give the user the time of each test so they can exclude it.
   When asking, offer, case by case, to test without the tools receiving the hits: before the
   simulation, wrap `fetch`, `sendBeacon`, XHR and the `src` of images, scripts and iframes so that
   requests to the vendors' and analytics domains are read, then dropped; afterwards, check in the
   resource timing that none left. This only stops what the browser sends to tags: a real form
   still reaches the site's back office, so a form is still never submitted and the event is still
   simulated with a `dataLayer.push`.
Report it in the audit workbook (SKILL.md, Step 8): tie each observation to the tag or custom
logic that explains it (a page view that is in fact a Google tag re-fired by a CMP script, for
example), give a verdict on the workbook's scale (SKILL.md, Step 8), and put the limits in the scope block.
Personal data sent in clear **to the client's own endpoint** is a point of attention, not an
anomaly: the server may hash or drop it before relaying; it becomes an anomaly once seen relayed in
clear to a vendor. An observed verdict on consent holds only for the states tested: without a
granular test (one vendor accepted, then withdrawn), write "OK for accept all / refuse all", never
that per-vendor gating is correct. What the container proves alone (the banner/container
comparison of SKILL.md, Step 6, family 1) is stated as proven by the container, not as observed. Limits:
- **incomplete by nature**: a tag can be 100% server and leave no trace in the browser, so seeing
  nothing proves nothing; a pixel returned by the server may also depend on the session (first
  page view only, for example). Some server tags still leave one trace: a tag that stores a click
  ID (a conversion linker, LinkedIn or Meta server tags...) sets a first-party cookie in the
  endpoint's response. Land on the site with test click IDs in the URL (`gclid`, `fbclid`,
  `li_fat_id`, `msclkid`, `ttclid` with a value such as `TEST_AUDIT`) and read the cookies set by
  the endpoint's response (Set-Cookie), per consent state: a cookie named after the vendor's click
  ID shows its server tag runs, and in which states;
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

## With Playwright in the cloud

`scripts/live_playwright.py` runs one scenario per call in a fresh headless Chrome session and
records everything in full on disk: a HAR (with response bodies) and a JSON (every request with its
full URL, body, initiator and the cookies its response sets; cookies and page state after each step;
console errors). It prints only a short summary. Run it from your working directory, not from the
skill folder (its records go to `./live/`): `python3 <skill folder>/scripts/live_playwright.py ...`,
written `live_playwright.py` below.

1. **Country first.** Run `live_playwright.py geo`: it shows the country the sites
   see. A cloud IP is often outside the visitors' country, and many CMPs apply another regulation
   by country (Didomi applies a US regulation to a US IP: banner shown, but every vendor enabled by
   default). The country can differ from one route to another (the shell and the browser may not
   leave through the same address): the one that counts is the browser's, which runs the tests.
   Say it, and set the consent tests accordingly:
   - **Didomi**: `--force-country FR` (or any code) makes Didomi apply that country's rules; check
     the `regulation` line of the summary. Only Didomi sees it: the server, the analytics and ad
     tools still see the cloud IP, so a geographic rule on their side is not simulated (say it in
     the scope block). Running the same scenario with the real cloud country also shows what
     visitors of that region get: report the differences, they are findings.
   - **Another CMP**: look for a country override it documents; without one, keep the consent
     tests for Chrome or say they reflect the cloud country only.
2. **One run per scenario.** Examples:
   - before the choice: `live_playwright.py run --url URL --name before --force-country FR`
   - refusal then next page: `run --url URL --name refuse --choice refuse --force-country FR --next URL2`
   - acceptance on the landing page, with test campaign and click IDs:
     `run --url URL --name accept --choice accept --force-country FR --land-params "utm_source=test_audit&gclid=TEST_AUDIT&li_fat_id=TEST_AUDIT" --next URL2`
   - a partial choice through the CMP API: `--choice-js "<code>"` with `--expect-vendors <ids>`.
     Tested for Didomi, one vendor with all its purposes, consent and legitimate interest (without
     the latter the vendor stays disabled, while Didomi's Consent Mode integration may still grant
     Google types: a hybrid state that looks like a valid choice). The ID is the one
     `Didomi.getVendorById` accepts: `google`, `facebook` for Didomi's own vendors, the number for an
     IAB vendor (`804`), `c:<id>` for a custom vendor:
     `const v = Didomi.getVendorById('<id>'); const t = Didomi.openCurrentUserStatusTransaction(); t.enableVendor(v.didomiId || v.id); t.enablePurposes([...(v.purposeIds || []), ...(v.legIntPurposeIds || [])]); t.commit(); return dataLayer.filter(e => e.event === 'didomi-consent').pop().didomiVendorsEnabled;`
     The returned list can still be the previous state (Didomi pushes its event just after the
     commit): `--expect-vendors` (IDs as in `didomiVendorsEnabled`, comma-separated) checks after
     the wait and makes the run INVALID when one of them is not enabled.
     A `return` in `--choice-js` or `--action-js` is recorded (`script_returns`): use it to check
     that the step did what you meant, instead of pushing a marker into the page.
   - a simulation without hits reaching the tools: `--action-js "dataLayer.push({...})" --drop-hosts <vendor and analytics domains>`.
     When the server endpoint's host also serves the container (a first-party loader), dropping the
     host breaks the tag manager: use `--drop-urls "<regex>"` on the hit paths only (for example
     the endpoint host followed by anything but the loader's `.js`). Matomo Tag Manager with
     `activelySyncGtmDataLayer` off reads `dataLayer` only at load: push to `_mtm` as well, or say
     the MTM tags were not tested by the simulation.
   - the user's server-side preview: `--header-host <endpoint host> --header "X-Gtm-Server-Preview: <value the user copies from the preview>"`
   - any run on a server-side setup: `--server-host <endpoint host>` (comma-separated if several),
     so that no test hit reaches the client's server (step 5 of the method). An `ALERT` line in the
     summary means a request to the endpoint escaped the interception: tell the user, with its time.
   The CMP buttons are found automatically for Didomi (tested), OneTrust, Cookiebot, Axeptio and
   tarteaucitron (usual IDs, not verified); otherwise pass `--accept-selector` / `--refuse-selector`.
   A choice that was not applied, or a failed script step, makes the summary open with
   "SCENARIO INVALID": rerun it, never read it as the intended state. `--screenshot` saves what the
   page shows after each step (a second banner, a challenge page).
   Several runs can go in parallel (separate processes).
3. **Summaries are a convenience, the record is the proof.** The summary lists every host called
   per phase (start from this unfiltered inventory, not from the vendors you expect), the cookies,
   those set by responses, and the Google hits; every value it cuts ends with `…[+N chars]`.
   Never state that something is absent (a vendor, a parameter, an identifier in a list) from a
   summary or a filtered extract: search the full record with
   `live_playwright.py find live/<name>.json "<regex>"`, which also searches
   response bodies, and write how the absence was checked. Even then, an absence holds for that
   browser record only (see the limits above).
4. **Test hits.** Records weigh about 10 MB per run (the HAR keeps response bodies): keep them in
   the working folder, never in the deliverable. Each run prints its start and end time: list them in the workbook so the user
   can exclude them (a test campaign value such as `utm_source=test_audit` helps).
5. **Limits specific to Playwright**: a site's anti-bot protection may serve a challenge page
   (check the status, the title and the inventory before reading anything else); a tool may behave
   differently in a headless browser (no hit where one is expected: confirm in Chrome before
   calling it a defect); no user sign-in, so no GTM web Preview; nothing is seen on screen unless
   you take a screenshot.

## Tests the user runs: Tag Assistant and GTM Preview

When no live check is run by you, or for what the user wants to see again, each "to confirm" gives its
test in the tool the user has, written so that someone who did not follow the audit can run it:
- the page or action that triggers it, the event to look for in Tag Assistant's timeline and the tag
  (its ID and, with an export, its name);
- what to see: the tag "Fired" or "Not fired" at that event, the variables' values in the Variables
  tab, the request in the browser's Network tab (host, and the parameter that settles it: `gcs` for
  Consent Mode, `en` and `ep.*` for a GA4 event, `id` for a pixel), and the Console for errors;
- the consent state to set first (fresh session, refuse, accept one category), when consent matters.
Warn that Tag Assistant shows a custom HTML tag as "Fired" even when its script throws and no request
leaves: "Fired" proves the trigger, never the request. Only the Network tab proves a request.

## In the workbook

After a live check, the default asterisk legend (verdict from the container alone, without a real test) is
no longer true: set `consent_asterisk_note` to what the asterisk then means (not observable from the
browser, such as what the server relays).

**A live check goes in the same workbook**, never in a separate answer: what was tested, what was
not and why go in `scope_limits`; a **Live test** sheet (`live_test`
key: one row per step and consent state, one column per destination, saying what left and from
where: browser tag, pixel returned by the server, nothing; `column_groups` separates what the
server triggers, seen only through browser clues, from what browser tags send, read in full in the
container), what was observed in the Server-side and
Consent rows (marked "observed"), and findings. Each observation is tied to the tag or logic that
causes it and gets a verdict on the same scale. Where a finding gave the expected effect per visitor
choice (`families.md`, family 1, "Effect of each visitor choice"), add what was observed next to it and
let the verdict follow the observation. List the test hits sent to production with their
time, so the user can exclude them: one finding "to exclude" in short, the detail per run in the
Live test sheet.
