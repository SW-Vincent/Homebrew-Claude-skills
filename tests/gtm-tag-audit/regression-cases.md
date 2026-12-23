# Regression cases

Behaviours the skill already has, each one added after a real audit got it wrong. A change to the skill must
not lose any of them. Cases with a scenario in `scenarios/` are checked by script; the others are checked by
reading the output of a scenario or a real case that contains them. When one of them gets a scenario, add
its folder name here.

## Consent

1. A tag evaluated only on the consented page view (page view, DOM ready) is flagged: the first page view and
   the visit's source are lost even though the visitor consented.
2. Partial consent is tested, not only "accept all" and "refuse all".
3. Consent Mode Basic or Advanced is judged on the blockers present on top of Consent Mode, never by
   accepting everything.
4. A vendor may sit in several purposes of the CMP: at least one refused category must block its tag. What is
   flagged is an execution that does not match what the visitor is told (CMP category vs tag manager
   category, or banner categories vs real behaviour).
5. Consent elements hard-coded in the page (a CMP's typed script tags tied to its vendor variables) are looked
   for by identifying the CMP and reasoning about it, not from a fixed list.
6. A container that reads a CMP's legacy vendor-consent variable (prefixed IDs that change with the
   regulation applied) is flagged "obsolete configuration, to check".
7. A CMP that does not load (blocked script) is detected and is part of the tests to run.
8. A page reloaded by a custom script after consent is withdrawn, which sends a page view with the vendors
   still consented, is consistent: not a defect.
9. Geography matters for live tests: consent behaviour can differ by country, so the tested location is stated
   (and forced on the CMP side when possible).

## Reading the container

10. The script's tables never truncate a condition's JavaScript (a truncated condition hid an impossible one).
11. A DOM element variable is shown with the attribute it reads.
12. A regular-expression pattern under a non-regex operator ("equals") makes a trigger or an exception
    inoperative and is flagged.
13. An unusual-looking variable may be specific to the site's environment: "to confirm", never "broken"
    without a test.
14. A native form trigger does not see a form inside an iframe; a custom event fed by a listener can.
15. Tags spread across several origins (a pixel loaded by another tool, a vendor loaded both hard-coded and
    through the tag manager) are reported as one family; a duplicate vendor is "to fix", not critical.
    Tags loaded from more than one source are a bad practice even with different IDs or vendors ("to watch",
    one source recommended: the tag manager); families combine and the most severe verdict wins (a second
    Meta pixel hard-coded with another ID and no consent condition is "to fix" through family 1). Scenario:
    `shopify-custom-pixel`.

## Server-side

16. Hits to a server-side tag manager are detected and what they carry is mapped; a vendor's server-side
    parameter builder is a clue of server sending.
17. The transport tag (Google tag to the server) is not subject to consent, and one page view per newly
    consented vendor is intended. Scenario: `server-side-transport-per-vendor` (read by a reader: a claim that
    must not appear; `check.py` tests the positive side, the two consent strings understood).
18. With two consent strings, the cumulative one decides server-side triggering and the update one avoids
    duplicate page views; with only one of them, the audit says what is ambiguous and tests it. Scenarios:
    `server-side-update-list-only`, `server-side-cumulative-list-only`.
19. A server-to-server tag can work without any visible call from the browser: not seeing the call only
    makes it a suspicion.

## Live check

20. Tests are targeted on what the container analysis makes relevant: not every vendor is tested, forms and
    purchases are not really submitted, and what the CMP exposes (variables, events) is compared with what the
    tag manager reads.
21. Embedded iframes (video players) often use facades: a vendor declared in the CMP without any sending is
    normal except on a page holding the element; potentially unused vendors are still listed.
22. The list of third parties called before consent is not exhaustive (some are called on some pages only).
23. A finding marked "to confirm" and not tested never comes with a fix.

## Page security policy

24. Under a nonce policy, the scripts GTM injects (template `injectScript`, external scripts of custom HTML
    tags) carry the page's nonce and are not blocked; only custom HTML inline scripts are, and Custom
    JavaScript variables come back empty without `'unsafe-eval'` (tested on GTM's runtime, 2026-12-17).
    A finding that says the nonce blocks a template's script is wrong. Scenario: `csp-ticketing` (read by
    a reader: added after its first runs, where both runs of the version without `references/csp.md`
    made that error).
25. A destination outside a policy read in the response headers is "to confirm" until the live check shows
    the violation in the console; a Report-Only policy blocks nothing. Scenario: `csp-ticketing`.
27. In a server container, the transformations decide what each tag receives: they are read with the tags they
    touch (sense of `allTagsExcept`, tag type exceptions). A tag that reads, through its variables, a key a
    transformation removes for it is "probably empty, to confirm", not proven; Google documents neither
    whether triggers see the original data nor how a variable evaluated for a tag behaves, so no finding
    states either as Google's rule (a real audit cited Google for the trigger rule, 2026-12-18; in the
    scenario, the version before the script read transformations made both errors). Scenario: `server-transformations` (the overclaim is read by a reader).
28. Personal data is followed end to end (page, web container, hit, server, vendors), each step said read or
    observed: an e-mail sent as a GA4 user property or event parameter is flagged (in clear, no enhanced
    conversions, against Google's terms), and what the server sends on is server to server, never called
    observed without a server preview (two real audits, 2026-12-18: "the e-mail is sent" without form or
    route, settled only after a second reading and tests). Scenario: `user-data-chain`.
29. A server container's export is read as its own container: clients and triggers on the client and event,
    built-in triggers named, what each template sends (addresses, IP and user agent, user data, returned
    pixels, cookies set), consent lists read by blocking triggers, unused elements; the Server-side sheet lists
    its incoming and outgoing flows (two real audits, 2026-12-18: summary lines empty, built-in trigger "?",
    templates and unused elements read by hand). Scenario: `server-transformations` (criterion 4).

30. A consent step that only switches a feature on (`HeatmapSessionRecording::enable`, `setConsentGiven`)
    holds nothing back unless the feature is off before it: the off state is looked for (container, page,
    the tool's library, an instance setting); not found, "to confirm", never OK, and not "to fix" from the
    container alone when the instance can switch it off. An OK resting on requests not seen needs a witness
    (Matomo HSR's `configs.php`). Real cases: three MTM pre-audits (2026-12-17) found that HSR, bundled and on
    by default, was only enabled at consent, by reading the tracker code; an "OK (observed)" had been drawn
    from an absence of HSR requests (2026-12-15). Scenario: `mtm-enable-only`.
31. Before a source is judged useless or without effect, what it loads is looked for: a Universal Analytics
    still loaded (container, page, CMP) can load a GA4 through its connected site tags (`gtag/js?id=G-…&cx=c`
    launched by `analytics.js`), possibly the container's own GA4 on another banner line. Removing it is never
    said to cut nothing before that request was searched for (real audit, 2026-12-18: "removing it loses
    nothing visible", wrong). Scenario: `ua-connected-tag`.

## Verdicts

26. A choice that belongs to the client, the facts being established, is "to decide" (not "to confirm": no
    test settles it): its own finding with the options and what each loses, never merged into a "to fix"
    finding, which points to it when the fix depends on it (Google & YouTube app against GTM in a Shopify
    pixel; Consent Mode Advanced or Basic; Universal Analytics kept on purpose; partial gating of a
    server-side transport). Scenario: `shopify-custom-pixel`.
32. One verdict for the same thing in SKILL.md and families.md: an active Universal Analytics is "to decide",
    every other leftover "to watch" (two files had disagreed, flagged by five audits, 2026-12-16 and 17).
    Page code read proves like the container; a latent defect stays "to fix"; no asterisk on what the
    sources establish; "to confirm" outranks "to watch" when it would be "to fix" if confirmed; two choices on
    the same tags make one "to decide" (real audits of 2026-12-16 and 17). Read by a reader on every scenario.
33. A tag manager is checked to really run (`gtm.start`, `google_tag_manager`) before the live check says it
    does not load: a content blocker or a VPN's DNS filter in the user's Chrome had stopped GTM while a
    `fetch` of the loader succeeded (two real live checks, 2026-12-17). Not in a scenario (live check).
34. The CMP is read in its own configuration wherever it is loaded (page, the site's own scripts, the
    container): categories and labels, each vendor's category, published values, event timing, Consent
    Mode. tarteaucitron's traps: with `dataLayer: true`, no `tac_consent_update` after "Deny all"; a service
    pushed without its ID does nothing; a vendor hard-coded and loaded by the CMP bypasses consent through
    its first copy (real pre-audits of 2026-12-16 and 17, found by reading the CMP's code). Scenario:
    `tarteaucitron-traps`.
35. Consent signals the script used to miss: tarteaucitron services declared in a custom HTML tag (GA4,
    Google Ads and Meta loaded by the CMP from GTM, real pre-audit 2026-12-17), and consent settings carried
    by a variable (a gallery template's configuration: Piano `requireConsent`, default mode). Unit tests.
36. `check_csp.py` says what it checked and what it could not: products loaded by tarteaucitron services, a
    Google tag whose ID is built from a variable, MTM custom HTML (inline scripts, hosts), a script address
    only known at run time (not the usual snippets, whose address is a literal argument), the MTM container
    file, Matomo hits sent with `alwaysUseSendBeacon`, GA4 hits sent to a server endpoint (real pre-audits of
    2026-12-17: "Products: none recognised" read as "nothing to check"). Unit tests; `csp-ticketing`.
37. A container cited in the page is not proven loaded (a data layer defined as a plain object before the
    snippet stopped the container, real pre-audit 2026-12-17); a third-party platform's own container next
    to the client's is a source of its own, with the action going to the platform. Read by a reader.
38. What the Google tags prove from their own settings: a page view sent twice (Google tag without
    `send_page_view: false` and a GA4 `page_view` event to the same ID on page load), `debug_mode` left on, a GA4
    purchase without `transaction_id`, a value without currency, a Google Ads conversion reading a purchase value
    with no order ID, several Consent Mode defaults (real pre-audits of 2026-12-16 and 17, anonymised). The
    settings tables are read in both forms (client code, export), values with brackets or cut included. Unit
    tests; scenario `purchase-completeness`.
39. Totals that are not known are not zero: when every platform's inactive tags are unknown (client code
    only), the KPI and the by-platform total say "unknown" (real MTM pre-audit, 2026-12-17). Unit test.
40. A carried-over pre-audit description is not repeated in the notes of the full audit (the name change stays
    in `changes`); the full audit follows the user's current language. Unit test; `pre-audit-to-full-audit`.
41. Blockers the script reads from the conditions (issue #25): a blocker that covers its trigger (tag 60 of the
    example container, which 8 cold runs found only by reading the rules), and blockers on another event than
    every trigger of their tag (`gtm.click` for `gtm.linkClick`, `gtm.dom` for `gtm.js`: two real pre-audits,
    2026-12-16), which never apply. A blocker narrower than its trigger is a normal exception, not flagged.
    Unit tests; scenario `consent-services-and-blockers`.
42. A tag waiting for another vendor's CMP service (five tags in a real pre-audit, 2026-12-16: Google Ads, Xandr and
    TikTok on the Meta service, GA4 on the Google Ads service); test hosts in firing conditions; a template ID
    (`YOUR_TAG_ID`). A placeholder measurement ID behind a server container stays a note (the three server-side
    scenarios keep `G-XXXXXX` on purpose); `G-XXXXXXXXXX`, the right length, is not flagged (Google's own
    documentation form, and the anonymisation of these tests). Unit tests; `consent-services-and-blockers`.
43. Variables nothing uses in client code (built-in types left out: compiled when enabled); a DOM element
    variable tested with `.+` noted like an unset Data Layer variable; optional Tags columns `vendor_id` and
    `consent`. Unit tests.
44. Script output noise (issue #22, real pre-audits of 2026-12-16): Google tag settings without destination are
    container-wide and apply to the destination tags' destinations, not to Google tags loaded by a Google tag tag
    (they keep their own settings); the gallery Meta template's consent field is translated (fbq consent grant before
    init unless exactly false); URL passthrough and Meta's Limited Data Use left off are no longer listed as consent
    signals, other false values stay. Unit test.
45. A data layer value that outlives its push (issue #36, real audit of 2026-12-18): a key some pushes leave
    out keeps its previous value in GTM's data model on a later event of the same page (form cleared without
    a reload); family 5 now covers the page as well as the server; "to fix" when the site code shows both the
    left-out key and the repeat; a default value on the variable is not the fix. Scenario
    `datalayer-persistence`.
46. Shopify custom pixel carrying GTM (real audit of 2026-12-17, anonymised): a Data Layer variable on `clientId`
    while the pixel pushes `client_id`, and a JavaScript variable reading `data` as a global while the pixel
    pushes it to the dataLayer, are always undefined in the sandbox; `ad_user_data` set from
    `saleOfDataAllowed` alone; Klaviyo and Swym app pixels named by their app ID (Swym listed as an app's own
    function); app scripts in the theme's `asyncLoad` listed as sources; the pixel's code and the page as
    rows of the source table. The scenario's pixel, which pushes every key its container reads and maps each
    type to its own boolean, gives none of these findings. Unit tests; scenario `shopify-custom-pixel`.
47. A long GA4 settings table in client code was cut at 300 characters in the view, so a currency or
    transaction_id at its end looked missing and the check flagged it; the tables are now kept whole (found
    while building the scenario `shopify-sandbox-reads`). Unit test.
48. The workbook's example spec described the example container tag for tag (names, tag 60 that never fires,
    Meta losing the first consented page view), and two scenarios run on that container: a run could copy
    names and findings instead of reading the container (issue #26). The example spec now describes a
    container of its own (Pinterest value sent as text, TikTok checkout fired on link clicks, Criteo product ID
    read in the page); the old spec is a test fixture. A unit test checks that no scenario input carries the
    example spec's tag names or hosts.
49. Lessons from parallel pre-audits (issue #21): a tag held by the wrong consent that only calls a function of
    the vendor's base tag (`ttq.track`) sends nothing without it: measurement lost, not a leak, written per
    visitor choice; a conversion fired by a trigger group whose member is the CMP's ready event with a consent
    condition reads consent once per page (the script flags it); two Google Ads IDs are "to watch" with the
    question, not an ANOMALY. Unit tests; scenario `consent-effects`.
50. Parallel audits in one folder overwrote each other's `view.json`: one working folder per container, files
    named with its ID and version, and the view's `meta` (version, ID from the file name for client code) checked
    before reading. Unit test.
51. A delivered audit updated in place: `merge_views.py --compare` drafts what changes (findings added, removed,
    verdicts and tag statuses changed). Unit test.
52. The Tags table as a normalised CSV (issue #17): `build_audit_xlsx.py --csv` writes the same English columns in
    every audit and language, with each tag's container, version and source. Unit test.
53. Each finding says what it rests on (G13): `basis` names the section applied (file and exact heading, checked),
    `--stamp` writes the skill version and a fingerprint per rule, `--recheck` lists the findings whose rule has
    changed or disappeared since, blind to a reflow. Unit test; scenario `consent-effects` (criterion 6).
54. API versions written in a server template are read and dated (G14): the script lists, per template, the
    vendor, where the version is written and the tags that use it, and flags a LinkedIn version a year or more
    older than the export used by an active tag; the finding compares each version with the vendor's dated list
    (retired and used: "to fix"; used by no tag: leftover, "to watch"). Real case (2026-12-18): a LinkedIn
    template kept a version LinkedIn had retired, every conversion was refused, seen only in the server
    preview. Unit test; scenario `server-template-api-versions`.
55. The view keeps the source file's fingerprint (`meta.source_sha256`, R18): two sources with the same
    fingerprint are the same container whatever version of the script read them (a re-audit compared a fresh
    extraction with a stored view and found differences that came from the script, 2026-12-21). Unit test.
56. Each finding keeps a stable id (R16): `--stamp` gives one to each finding without (`f-` and six hex digits),
    keeps those already there and refuses a duplicate; `compare_specs` follows a reworded finding by its id. Real
    case (2026-12-21): findings added to stored audits renumbered the next ones, and the notes written elsewhere
    had to be matched again by title. Unit test.
57. `--stamp` rewrites spec.json in the layout it was read in (indent, escaped or kept accents, final newline), so
    a stamp shows in a diff as the lines it adds only (R17; a re-audit of 24 stored audits rewrote every spec,
    2026-12-21). Unit test.
58. The summary order accepts a "to confirm" that would be "to fix" once confirmed before the "to watch" rows,
    after the "to fix" rows, as `SKILL.md` step 7 says (R20): the script refused it, and 4 runs out of 6 followed
    the script and made up for it with the highlight (scenarios consent-effects, consent-services-and-blockers,
    csp-ticketing, 2026-12-22). Unit test.
59. A leftover data layer variable whose key a custom HTML tag still reads with `dataLayer.get('key')` says so in
    the Check (R23): six runs of the three server-side scenarios had to find out by reading tag 20 that the "unused"
    variable's key was the consent list the tag relies on (2026-12-22). Unit test; scenarios `server-side-*`.
60. A Google Ads conversion with a value and no order ID is checked when its firing event is a purchase one
    (`purchase`, `checkout_completed`...), not only when the value's name says purchase (R24): a value read from
    `ecommerce.value` on Shopify's `checkout_completed` went unchecked (scenarios shopify-custom-pixel and
    csp-ticketing, 2026-12-22); a conversion fired on the start of the checkout stays out (a real pre-audit flagged
    one, 2026-12-16). Unit test.
61. A tarteaucitron push that declares several services (`push('facebookpixel','googleads','gtag','tiktok')`) lists
    them all in the tag's Consent signal, not the first one only (R26, three runs of consent-services-and-blockers,
    2026-12-22). Unit test.
62. A server template that only builds Meta's `user_data` object from the IP and the browser is not said to read
    `user_data` (R21): a read is `getEventData('user_data...')` or an access to `.user_data`, not a field name
    written for the vendor (4 runs, scenario server-template-api-versions, 2026-12-22). Unit test.
63. A key the Shopify custom pixel pushes that nothing in the container reads is listed, and for `page_location`,
    `page_title` and `page_referrer` the Check says the Google tags send the sandbox frame's value instead (R25,
    4 runs of shopify-custom-pixel, 2026-12-22). Unit test.
64. Leftovers (R8): a data layer variable on a `gtm.*` key is how GTM compiles its built-in variables and is not
    listed; in an export, variables used only by unused triggers are listed as leftovers with them; listeners that
    only paused tags use are noted (real pre-audits listed 13 and 6 of them by hand, 2026-12-17). Unit test.
65. Script checks that missed their case (R11): a regex alternation between groups or bare (`(a)|(b)`, `a|b`) under
    a plain-text comparison, said "always true" when negated; a Matomo trigger that requires `equals` X and a pattern
    X does not meet; identical GTM tags; a `server_container_url` without protocol; a Consent Mode default set by a
    CMP template's settings table counted with a `gtag('consent','default')` (each found on a real pre-audit,
    2026-12-17). Unit test.
66. `merge_views.py --compare` treats a verdict or a tag status in another language as the same, and says why the
    findings cannot be matched when the two specs share no id (R22, 4 runs, 2026-12-22). Unit test.
67. A `user_data` passed as a plain GA4 event parameter is not said to be hashed: observed in clear in the request
    (`ep.user_data.email`, two live checks, 2026-12-22); section 3 of the server reference says so.
