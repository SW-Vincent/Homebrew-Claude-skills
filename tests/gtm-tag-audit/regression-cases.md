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

## Verdicts

26. A choice that belongs to the client, the facts being established, is "to decide" (not "to confirm": no
    test settles it): its own finding with the options and what each loses, never merged into a "to fix"
    finding, which points to it when the fix depends on it (Google & YouTube app against GTM in a Shopify
    pixel; Consent Mode Advanced or Basic; Universal Analytics kept on purpose; partial gating of a
    server-side transport). Scenario: `shopify-custom-pixel`.
