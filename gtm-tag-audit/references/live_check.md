# Verification on the live site

Read this after the container audit, when a browser tool is available (Claude in Chrome) and the
user agrees. Server-side specifics (hybrid hits, pixels returned by the server, event tags that
depend on the Google tag) are in `references/server_side_user_data_consent_apis.md` section 2.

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
   parameter **names** and whether a value is present, never the values themselves. The browser
   tool may refuse to return text that looks like a query string or a cookie: return names and
   short flags only, and for a long output write it into a full-screen overlay in the page and
   read it with the page-text tool.
2. **Start from a clean state, then test the consent states that matter.** With the user's
   agreement, delete the site's cookies and storage, then load a new page (a page still open can
   set cookies again). Cookies set by the server as HttpOnly (first-party ID) cannot be deleted by
   a script: say so. Usual states: before the choice, after a refusal (next page), after an
   acceptance (same page and next page); a category alone (statistics only, marketing only) only
   to confirm a gap found between the banner and the containers, or what reading cannot settle
   (SKILL.md, Step 5), not for every vendor; a single vendor accepted then withdrawn when consent
   is applied per vendor. Basic or Advanced is judged on the states before the choice and after a
   refusal, per product, never on "accept all". A Google tag gated on another category than its
   product's is such a gap: it can fire with its consent type denied, an Advanced behaviour of
   that tag alone that only the partial choice shows (an ads conversion sent with `ad_storage`
   denied, for example). After "accept all", read the effective state of every consent type (`gcs`,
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
   Tie every vendor request to the script that loaded it (initiator, script tag, loader
   attribute). A vendor absent or paused in the containers but seen on the site is loaded
   elsewhere, often by another tool (a marketing automation script loading its ad pixels, a chat
   or CMS plugin): report it as a scattered tag pushed by another solution, with the consent it
   really follows.
5. **Warn before simulating**: a simulated event is a real production hit. The server may turn it
   into a vendor conversion (Google Ads, Meta lead...) and it lands in the analytics data. Ask
   first, simulate each event once, and give the user the time of each test so they can exclude it.
   When asking, offer, case by case, to test without the tools receiving the hits: before the
   simulation, wrap `fetch`, `sendBeacon`, XHR and the `src` of images, scripts and iframes so that
   requests to the vendors' and analytics domains are read, then dropped; afterwards, check in the
   resource timing that none left. This only stops what the browser sends to tags: a real form
   still reaches the site's back office, so a form is still never submitted and the event is still
   simulated with a `dataLayer.push`.
Report it in the audit workbook (SKILL.md, Step 7): tie each observation to the tag or custom
logic that explains it (a page view that is in fact a Google tag re-fired by a CMP script, for
example), give a verdict on the workbook's scale (SKILL.md, Step 7), and put the limits in the scope block.
Personal data sent in clear **to the client's own endpoint** is a point of attention, not an
anomaly: the server may hash or drop it before relaying; it becomes an anomaly once seen relayed in
clear to a vendor. An observed verdict on consent holds only for the states tested: without a
granular test (one vendor accepted, then withdrawn), write "OK for accept all / refuse all", never
that per-vendor gating is correct. What the container proves alone (the banner/container
comparison of SKILL.md, Step 5) is stated as proven by the container, not as observed. Limits:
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
