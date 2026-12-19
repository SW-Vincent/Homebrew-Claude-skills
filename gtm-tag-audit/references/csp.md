# Content-Security-Policy: does the data leave the page?

Read this when a page of the audited site sends a Content-Security-Policy (CSP), when Google's Tag
Diagnostics reports "Your website's security settings are blocking measurement", or when the live
check shows "Refused to load / connect / frame" in the console. The container can be perfect and
still measure nothing on a page whose policy does not allow its destinations.

## 1. Read the policies of each production host

The policy is set by the server of each page, so it often differs from one host to another (the
main site has none, the ticketing or checkout host on another platform has a strict one). Read at
least the home page of each production host of the container and the pages where conversions fire
(checkout, confirmation, forms), saving both the headers and the HTML:

```
curl -sSL -D <host>.headers -o <host>.html "https://<host>/<path>"
```

Policies come from three places, all read by the script: the `Content-Security-Policy` header
(enforced), `Content-Security-Policy-Report-Only` (reports only, **blocks nothing**), and a
`<meta http-equiv="Content-Security-Policy">` in the HTML (enforced, without `frame-ancestors`).
Several policies on one page all apply: a request must pass each enforced one. With `-L`, curl
saves the headers of every redirect; the script keeps the last response. The page was fetched
from the workspace, without consent, and a server can answer differently by country or after the
cookie choice: say so in the source limits.

## 2. Compare with the container

```
python scripts/extract_container.py <file> --all --out view.json
python scripts/check_csp.py --view view.json --page https://<host>/<path> <host>.headers <host>.html \
       [--page ...] --google-tld fr --out csp.json
```

`--google-tld` is the country domain of the audience (`fr`, or `fr,be`): Google Ads and GA4 call
`www.google.<TLD>` of the visitor's country, and a policy cannot list them with a wildcard, so each
TLD needed must be named. The script prints, per page and per policy:

- **container loading**: whether the policy lets the snippet and `gtm.js` run. With a nonce or
  `'strict-dynamic'`, it depends on the snippet carrying the nonce (see section 3): "to confirm".
- **custom HTML tags with an inline script are blocked**, and **Custom JavaScript variables return an
  empty value**: see section 3.
- **per product** (GA4, Google Ads, Floodlight, Microsoft Clarity, LinkedIn Insight Tag, the
  server-side endpoint): the hosts the vendor's documentation requires that the policy does not
  allow, directive by directive, and the hosts allowed only partly (`*.google-analytics.com`
  required, only `region1.google-analytics.com` listed).
- **hosts read in the code** of custom HTML tags and templates: scripts they load, `<img>` and
  `<iframe>` they insert, image pixels built with `new Image()` (not `<noscript>` content, which never
  loads when JavaScript runs). A missing directive is reported with the one that decides in its place,
  e.g. `script-src-elem (falls back to script-src)`: the policy is fixed there.

The script also says what it checked (`Checked` line: products from their documentation, hosts read
in the code), so an empty list of findings is read against it, never as "everything is allowed".
Its notes name what it could not check: a script whose address is only known at run time (a template
whose `inject_script` permission holds a wildcard, a custom HTML `src` built from a variable), a
vendor loaded by tarteaucitron's services in a tag (Google products are checked, others only by the
hosts read), the MTM container file itself (its host is in the page's loader), and Matomo hits sent
with `alwaysUseSendBeacon` (connect-src; img-src is then only a fallback). With GA4 hits going to a
server endpoint, `gtag.js` still loads from `www.googletagmanager.com` and the GA4 collection hosts
matter only for hits sent without the transport (family 4): Google's guide does not say which a
server setup still needs, so say it as such rather than report them as plainly missing.

Rules the script applies, as browsers do: a missing directive falls back to `default-src` (and
`frame-src` to `child-src` first); `*.example.com` does not cover `example.com`; `'self'` is the
page's exact origin, so a first-party subdomain (a server-side endpoint `sgtm.example-shop.com`)
must be listed by name; a source with a path covers only that path; with a nonce or a hash,
browsers ignore `'unsafe-inline'`; with `'strict-dynamic'`, they ignore hosts and `'self'` for scripts.

**Verdicts.** A destination outside an enforced policy is "to confirm" from the headers alone (the
policy may differ on the pages where the tag fires, and a vendor's list holds hosts that are not
called in every setup), with the test: the console of the page where the tag fires. It becomes "to
fix (observed)" once the live check shows the violation. Name the tags and conversions affected,
and the hosts to add per directive with the vendor's documentation as the source. A Report-Only
policy is "to watch" at most (it announces a future block). A Google Tag Diagnostics alert on
security settings is a clue for Google tags only, never proof for other vendors.

Two exceptions to "to confirm", from section 3's tests: **a block the policy proves whatever the page**
(custom HTML inline scripts under a nonce policy without `'strict-dynamic'`, Custom JavaScript
variables without `'unsafe-eval'`) is `ANOMALY`, "to fix", on the pages whose policy was read. And
**a blocked tag others depend on** weighs more than its own role: a Consent Mode default written as
custom HTML under a nonce policy leaves every Google tag running with no default state; an empty
Custom JavaScript variable silently changes the triggers and conditions that read it. Say also **what
still works**: under a nonce policy with a nonce-aware snippet, the container, Google's own tags and
the templates' injected scripts run (GTM copies the nonce). When the asterisk carries verdicts drawn
from the headers, set `consent_asterisk_note` in the spec: the default legend speaks of consent read
in the container alone.

## 3. GTM under a nonce or `'strict-dynamic'` policy (tested 2026-12-17)

Tested with GTM's real runtime in Chrome (a test container on localhost, nothing sent to vendors):

| Policy (`script-src`) | Container | Custom HTML inline script | Custom HTML external script, template `injectScript` | Custom JavaScript variable |
|---|---|---|---|---|
| `'nonce-…'`, nonce-aware snippet | loads | **blocked**, even with a nonce written in the tag | runs (GTM copies the page's nonce) | **empty** without `'unsafe-eval'` |
| `'nonce-…' 'strict-dynamic'` | loads, also with the classic snippet | runs | runs | **empty** without `'unsafe-eval'` |
| `'nonce-…'`, classic snippet | **blocked** (`gtm.js` has no nonce): no tag runs | - | - | - |
| `'unsafe-inline'` + hosts, no nonce | loads if `www.googletagmanager.com` is listed | runs | runs only if its host is listed | **empty** without `'unsafe-eval'` |
| Report-Only | nothing blocked, violations reported | | | |

Why: the runtime's script loader copies the nonce of the page's first `script[nonce]` to the
scripts it injects, but recreates custom HTML inline scripts with `createElement` without any nonce;
Custom JavaScript variables are evaluated with `eval`. Matomo Tag Manager's custom HTML tags are
listed with the same rule, but MTM was not tested: whether it copies the page's nonce is "to confirm"
in the console. Google's guide says the same for variables
and recommends custom templates instead. An empty variable raises no visible error: a trigger,
blocker or consent condition reading it silently gets an empty value, so trace what depends on it.

## 4. Sources of the requirements

| Vendor | Source | Checked |
|---|---|---|
| Google tag, GA4, Google Ads, Floodlight, server-side, Merchant Center | [Google tag platform: CSP guide](https://developers.google.com/tag-platform/security/guides/csp) | 2026-12-17 (page updated 2026-12-08) |
| Microsoft Clarity | [Clarity Content Security Policy](https://learn.microsoft.com/en-us/clarity/setup-and-installation/clarity-csp) | 2026-12-17 (page updated 2025-08-13) |
| Matomo | [Matomo FAQ: CSP](https://matomo.org/faq/general/faq_20904/): the Matomo host in `script-src`, `img-src`, `connect-src` | 2026-12-17 |
| LinkedIn Insight Tag | [Troubleshoot the Insight Tag](https://www.linkedin.com/help/lms/answer/a425696): domains not to block, no directives | 2026-12-17 |

No official CSP documentation was found for the Meta Pixel, Microsoft Advertising UET or the TikTok
Pixel: the script checks only the hosts read in the container's code, and the finding says to check
the vendor's documentation and the live test. Update this table, and the lists at the top of
`check_csp.py`, when a vendor's page changes.
