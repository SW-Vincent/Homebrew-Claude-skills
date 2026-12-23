# Homebrew Claude skills

Homebrew Claude skills, mostly for Web Analytics purposes.

## gtm-tag-audit

Audits tag management containers (**Google Tag Manager**, **Matomo Tag Manager**, **Tag Commander**) and produces an Excel workbook: for each tag, where the data goes, which data exactly, under which conditions, and what the consent mechanism is.

Two modes:

- **Pre-audit**: from the client-side code of a site (`gtm.js`, `container_<ID>.js`, `tc_*.js`), with no access to the container.
- **Full audit**: from a container export (tag, trigger and variable names available).

The two modes complete each other on one container version: the export gives names and the parameters of paused tags; the client code gives what the export lacks (listeners, destination tags, Google tag settings made on the Google Ads side). To turn a pre-audit into a full audit, attach the export of the **same version** as the client code you audited: Claude merges the two with `merge_views.py`, keeps the pre-audit rows (now named), adds what was hidden and re-reads the findings concerned. Two different versions are refused.

Several tag managers can be audited side by side in one workbook, with duplicates and inconsistencies flagged.

When a page of the site sends a **Content-Security-Policy**, Claude reads it from the response headers of each production host and compares it with what the container needs (`check_csp.py`): the hosts each product requires according to the vendor's own documentation, custom HTML tags blocked by a nonce policy, Custom JavaScript variables left empty without `'unsafe-eval'`. A blocked destination is "to confirm" until the live check shows the violation in the console.

On a **Shopify** store, GTM often runs in a custom pixel rather than in the page, and Shopify decides when it loads. Claude reads the page and the code of its custom pixels (`read_shopify.py`): which pixels load before any choice (no consent purpose declared), what the pixel pushes to the container and in which form, the container variables that read a key or a global the pixel never creates (always empty in the sandbox), the keys it pushes that nothing reads (a `page_location` unread means GA4 records the sandbox address), which Shopify consent choice each Consent Mode type follows, the sources that load tags besides GTM (apps named by their app ID such as Klaviyo or Swym, theme, app scripts loaded by the theme's asyncLoad, other pixels) and an app loading the same IDs as GTM (Google & YouTube, Meta, TikTok...), and which consent tool drives Shopify's Customer Privacy API (Shopify's banner, a CMP app, an external CMP). The pixel's code and the page are listed as sources in the workbook next to the container.

**Model**: use a strong model with high reasoning effort. Tested with good results on Opus 5.5 at high effort; Sonnet at medium effort gave poor results. Claude says so before starting if it runs on a lighter setting.

### Usage

Attach the container **as a file** (pasted text or a URL is not enough: the content may be truncated), then ask, for example:

> Here are the gtm.js and the Matomo container code of this site, do a pre-audit.

To find the file: open the browser DevTools Network tab, reload the page and filter on `gtm.js`, `container_` or `tc_`.

### Output

A workbook (**Summary** with verdicts and actions, **Findings**, **Tags**, **Consent**) and a short summary in the chat. Both follow the language of your conversation.

The build script refuses an inconsistent workbook: a status outside the vocabulary, a verdict outside the scale (to fix, to decide, to watch, to confirm, to exclude, OK) or out of its order (a "to confirm" that would be "to fix" once confirmed may come before "to watch"), a category missing from the list. With no active tag, its totals show 0.

⚠️ The container reading is static: what it cannot settle is marked "to confirm", with the test that settles it. Consent is often handled by the cookie banner rather than the tag manager, hence the asterisks in the workbook.

### Live check: Chrome or Playwright

After the container audit, Claude can check the live site. It asks which browser to use:

- **Claude in Chrome**: your own browser, from your country, with your extensions and sign-ins. Simple to follow, but slower and limited to what the extension can read.
- **Playwright** (headless browser in Claude's cloud workspace, needs network access to the site): full network capture (HAR, initiators, cookies set and sent), the cookie banner blocked on purpose, the visitor's country forced on the banner, vendor requests dropped during a test. The workspace's IP address may be abroad (often the US): Claude says when the banner or the tags may behave differently by country.

On a server-side setup, test hits never reach the client's server unless you agree: with Playwright, every request to the server endpoint except the scripts it serves is intercepted, masked paths and the Google tag's service-worker iframe included, and service workers are blocked during the test. With your agreement, a hit can be let through to read what the server answers (the pixels and calls it asks the browser to make).

Either way, a test that does not reach the intended state (a consent choice the banner did not apply) is marked invalid rather than read, and test hits sent to production are listed with their time so you can exclude them.

### Checks made for you

The findings are grouped in six families, common cases first: the cookie banner is in place but consent is not applied (including when the banner fails to load, a test always made); Google Consent Mode, Basic or Advanced; tags scattered across tools and duplicates (tags loaded from more than one source are a bad practice, "to watch", with one source recommended, the tag manager; the same tag loaded twice is "to fix", even when nothing is tracked twice); server-side tags that reach Google instead of the server; the scope of the consent variables sent to a server container; configuration errors the container proves on its own. One finding can belong to several families: the most severe verdict sets its level. A choice that belongs to the client (Consent Mode Advanced or Basic, Universal Analytics kept or not, a platform's own app against the tag manager) is "to decide": its own finding, with the options and what each loses, never merged into another. In more detail:

- A tag gated on consent but only evaluated at page load (page view, DOM ready...) is flagged: on the page where the visitor first accepts, it does not fire, so the first page view and the origin of the visit are lost.
- A blocker that contradicts its own trigger, duplicates across tools, leftovers (an active Universal Analytics is "to decide", every other leftover "to watch"; a variable nothing uses but whose key a custom HTML tag still reads with `dataLayer.get` is flagged as such; GTM's built-in variables compiled on `gtm.*` keys are left out, variables used only by unused triggers count as leftovers, and listeners only paused tags use are noted). Before a source is judged useless, the audit looks at what it loads: an old Universal Analytics can still load a GA4 through its connected site tags, so its removal is never said to cut nothing without that check. Two tag managers in one page, and a Google tag loaded by a CMS module, count as sources.
- What each visitor choice causes, written per choice: a tag held by the wrong consent that only calls a function of the vendor's base tag sends nothing (measurement lost, not a leak); a conversion fired by a trigger group whose member reads consent when the CMP loads misses every later acceptance (flagged by the script). Several IDs of one vendor are "to watch", with the question to the client. Each "to confirm" comes with its test for the tool the client has (Tag Assistant: event, tag, what to see in Network and Console).
- A consent step that only switches a feature on holds nothing back unless the feature is off before: a Matomo tag that only enables Heatmap & Session Recording, in a container that bundles the tracker, is flagged by the script and stays "to confirm" until the default state is found. An "OK" based on requests not seen needs a witness, and a tag manager is checked to really run before it is said not to load (a content blocker or a VPN filter in the test browser looks the same).
- Verdicts: what the page code proves counts like the container; a defect without effect today is still "to fix", said latent; no asterisk on what the sources establish; "to confirm" outranks "to watch" when it would be "to fix" if confirmed; two choices on the same tags make one "to decide".
- Matomo Tag Manager read in full from the client code: each variable with its interface name (kept in the tags and triggers that use it), what it reads and who uses it; the Matomo configuration summarised (consent required or not, tracker modules on, tags that drive consent); mechanical checks as for GTM (blockers that last or come too late, a query string searched in the page path, contradictory conditions, identical tags, unused triggers and variables).
- Matomo Tag Manager blockers, which work differently from GTM's: once met, a blocker keeps the tag blocked until the page is reloaded and cannot undo a tag that already fired. A blocker on a frequent click that silences an event tag for the rest of the page, or one that always comes too late, is flagged, with a firing condition recommended instead. Comparison rules (case, right and middle clicks counted by click triggers) are taken into account.
- GTM Google tag settings and destination tags (October 2026 onwards): Consent Mode default, data transmission controls, events collected automatically, user-provided data, cross-domain, conversions defined in Google Ads (client code only).
- Conditions that can never match as intended, such as a custom event `.*` with the "Use regex matching" box unchecked (GTM). In conditions and the variable list, a URL variable on a query parameter shows its key (`{{url.QUERY:p}}`), and a custom template variable shows its settings, so two configurations of one template (two site IDs) are told apart.
- Findings proven by the container are told apart from those that depend on settings it does not show (vendor interface, banner, site markup): the latter come with the test that settles them, which Claude can run on the live site if you agree.
- Server-side tagging: are hits sent to a server endpoint, and which events and parameters (extra **Server-side** sheet). What the server then relays is not in the web container; part of it can be checked afterwards on the live site, since many server-side setups also leave vendor hits in the browser, sent by a web tag or returned by the server (incomplete by nature: a tag can be fully server-side; a simulated event is a real production hit, unless you accept that Claude drops the vendors' requests in the page during the test; forms are never submitted, since a real one would still reach the site's back office). The results go in the same workbook, with a **Live test** sheet: what left, step by step and per destination.
- User-provided data: enhanced conversions, advanced matching, with the fields sent and where they are read.
- A server container export is read with its clients (the GA4 client and the FPID cookie it may set) and its transformations: what each removes, keeps or adds, and which tags it touches. A parameter the web container sends can thus be shown as never reaching a server tag, and a tag or trigger that reads a removed key is flagged.
- A server container's export is read as its own container: what each server tag sends (addresses, IP and user agent, user data, returned pixels, cookies set), the consent lists its triggers read, unused elements; the Server-side sheet lists its incoming and outgoing flows.
- API versions written in a server container's templates (LinkedIn, Meta, TikTok, Pinterest, Snap...) are listed with the tags that use them: a vendor retires its versions on its own calendar, so a container that never changes can stop sending. The audit compares each version with the vendor's dated list; a retired version used by an active tag is "to fix". The workbook's extraction also records the source file's fingerprint, to tell later whether the container itself changed.
- Personal data is followed end to end, from the page to the vendors, each step said read or observed; an e-mail sent as a GA4 user property or event parameter is flagged.
- Access tokens and API keys written in clear in a container (common in server containers, for conversion APIs) are masked in what the script outputs; the audit says where they are, never their value.
- Consent templates that drive Google Consent Mode: each consent type must be tied to an identifier the banner really publishes, otherwise it stays denied whatever the visitor chooses.
- What the cookie banner tells the visitor against what runs: each vendor's consent condition in the container is compared with the categories the banner gives it (a tag gated on another category, or missing one, in either direction; unclassified cookies). Live tests with a single category accepted then confirm only the gaps found, and show the Consent Mode behaviour that "accept all" cannot: Basic or Advanced is judged before the choice and after a refusal.
- Native form or click triggers aimed at a form shown in an iframe, which they never see; and listener tags, whose own consent condition applies to every conversion that relies on them.
- Server-side setups with a transport tag: it is not expected to be gated on consent, and one page view per newly accepted vendor is intended. What matters is which consent list each hit carries (the cumulative one, the one of the last update, or both) and what that implies on the server, which has no page scope.
- A GTM variable that is not set is compared as the text "undefined": a condition such as "matches `.+`" then passes. Typical case: the banner is blocked, the consent variable is never set, and tags meant for the server send straight to Google.
- On the live site, vendors loaded by another tool rather than by the containers (a marketing automation script loading ad pixels, for example).
- Content-Security-Policy (`check_csp.py`): a page answered by an error or a bot protection challenge is reported as not read, never as "no policy"; a server endpoint written without protocol is checked as https and flagged. The script says what it checked and names what it could not (a script address only known at run time, vendors loaded by the CMP's services, the Matomo Tag Manager container file); Matomo Tag Manager custom HTML is checked like GTM's.
- The CMP read in its own configuration wherever it is loaded (page, the site's scripts, the container): categories, each vendor's category, published values, when its events fire, and tarteaucitron's traps (no event after "Deny all" with `dataLayer: true`, a service without its ID, a vendor hard-coded as well as loaded by the CMP). Consent settings carried by a variable and tarteaucitron services declared in a tag are flagged by the script. A container cited in the page is checked to really load, and a third-party platform's container counts as a source of its own.
- Vendor consent modes besides Google's: Microsoft UET, Meta, Piano Analytics (hybrid measurement), TikTok, Pinterest.
- Settings read for what they do rather than listed raw: the gallery Meta pixel template's consent field (it grants consent before the pixel starts unless set to false), Google tag settings without destination (container-wide: they apply to the destinations connected by destination tags), and settings left off by default dropped from the consent signals.
- Values that outlive their push: a data layer key that some pushes leave out keeps its previous value on a later event of the same page (a form sent twice without a reload); on the server, what each hit carries (two consent lists).
- Mistakes the conditions prove, flagged by the script: a blocker that covers its own trigger (the tag never fires) or that fires on another event than the tag's triggers (it never applies), a tag waiting for another vendor's consent service in the cookie banner, a placeholder ID (normal behind a server container, then only noted), test hosts in firing conditions, variables nothing uses. The Tags sheet can carry two more columns: the vendor ID and what holds the tag until consent. The Tags table can also be written as a CSV with the same English columns in every audit (`--csv`), to compare audits. Each finding names the rule of the skill it applies; `--stamp` records the skill version and gives each finding a stable identifier (kept when the audit is redone, so notes written elsewhere still point to it), and `--recheck` later lists the audits whose findings rest on a rule that has changed.
- What the Google tags prove from their own settings, flagged by the script: a page view sent twice (a Google tag that sends its own and a GA4 `page_view` event), `debug_mode` left on, a GA4 purchase without `transaction_id`, a value without currency, a Google Ads conversion with no order ID that reads a purchase value or fires on a purchase event, several Consent Mode defaults on one page (a CMP template's settings table included), identical tags, a server container URL written without `https://`. Rarer forms are described for the audit to look for: a page view counted twice on a single-page application, a tag set to fire once per page whose second trigger is the banner choice, a JavaScript variable that classifies URLs in the wrong order. On the live site, a test browser that exits outside Europe may not see the banner at all; the audit then says so rather than reporting tags sent before consent.

### Tests

```
python -m unittest discover -s tests/gtm-tag-audit
```

The tests run both scripts on the anonymised example containers (`gtm-tag-audit/references/examples/`). Run them after any change to a script.

`tests/gtm-tag-audit/scenarios/` holds end-to-end scenarios for a fresh conversation: each has an anonymised container (`input/`), the prompt to give (`prompt.md`), what the audit must and must not say (`expected.md`) and a `check.py` that reads the workbook produced. They cover a server-side transport tag sending one page view per vendor, a consent setup sending only the update list or only the cumulative list, a pre-audit turned into a full audit with the export of the same version, a ticketing page whose Content-Security-Policy blocks Google Ads conversions, a Shopify store whose GTM runs in a custom pixel, a container in a Shopify pixel reading values the pixel never gives it, Matomo Tag Manager blockers that last for the page or come too late, a server container whose transformations decide what each tag receives, conversion API templates written for API versions their vendors retire, the e-mail of two forms followed from the page to the vendors, a Matomo module switched on at consent and never off, an old Universal Analytics that may still load the container's GA4, three tarteaucitron traps, page views and purchases GA4 and Google Ads cannot count right, tags waiting for another vendor's consent with blockers that never apply, a form value that outlives its submission, and what each visitor choice causes when a tag waits for the wrong consent or a trigger group reads consent once. Before publishing a change, run them with the previous version and the new one, twice each, and compare with `compare_runs.py` (method in `tests/gtm-tag-audit/scenarios/README.md`).

## matomo-mcp

Guides Claude when it queries Matomo through the official [MCP Server plugin](https://plugins.matomo.org/McpServer) (matomo-org/plugin-McpServer). **Read-only**: it never creates or changes anything in Matomo, even when write tools are exposed.

What it enforces:

- **Account and site first.** With several Matomo connectors, Claude asks which account to use; within an account, it never guesses the site (one account holds several sites, one site can cover several domains).
- **No silent guesses.** "Leads" or "conversions" are mapped to a goal only after you confirm it; an "X by Y" request is answered with a real cross, or Claude stops and says what is missing (saved segment, custom report).
- **Saved segments only**, passed exactly as stored; Claude never creates segments nor triggers archiving.
- **Reading the figures right**: segments select visits (not rows), goal counting per hit or per visit, last non-direct attribution, unique visitors only for some periods, the "Others" row and incomplete page reports, consent gating and double tagging.
- **Visitor log**: never queried. If you ask for visit-level data, Claude checks without reading any visit whether the connector exposes it, and tells you what to report to the administrator.

### Usage

Install the skill, connect a Matomo instance through the MCP Server plugin, then ask in plain language, for example:

> How many quote requests on the member site last month, by device?

Expect a few questions before the first figure (account, site, which goal): they are grouped in one message.

### Tested against

A Matomo Cloud instance with MCP Server 5.1.2 (November 2026), read-only raw API access.

## Data Studio (datastudio-reader, datastudio-deck-update)

Two skills for **Data Studio** (formerly Looker Studio) reports. Google's public API returns no report data, so these skills read what the report itself loads, in your own browser session: they need **Claude in Chrome**, and they only see reports you can open (public, unlisted link or shared with you).

- **datastudio-reader** reads a report: page by page, each chart with its title and section, field labels, formats and formulas, exact (unrounded) values, comparison period and totals. Other periods can be read by changing the date control, as a viewer would. When asked to check a report, or when it is read with edit access, it also reports scalability issues (theme colours set by hand outside the theme, no UI Kit page) and proposes the fix, without changing anything.
- **datastudio-deck-update** updates a deck or report with those figures, typically last quarter's steering committee deck rolled over to the next quarter. It maps each slide to its chart in the report, checks that the extraction gives back the previous deck's figures on the previous period, extracts the new period, computes everything by code, and rebuilds charts from raw values. It keeps the previous deck's structure and texts, writes factual takeaways only, and lists what the dashboard cannot update.

Install both: datastudio-deck-update relies on datastudio-reader.

### Usage

> Here is the link to the dashboard, give me the figures of the Activation page.

> Update the attached COPIL deck to the next quarter with this Data Studio report.

### What they will not do

- **Read-only.** No data request is built or altered; the skills only capture the report's own requests. Data is never refreshed ("Refresh data" re-queries every data source).
- **Disabled download is respected**: if the owner turned off download for viewers, nothing is extracted.
- **Quotas and costs.** Every query that is not in Data Studio's cache reaches the data source: Google Analytics 4 Data API tokens and concurrent requests, query costs on BigQuery or other warehouses. Each page is loaded once, the period is changed only when needed (two or three times), tables are paged only as far as needed.
- **No downloads** on your machine (Export, PDF, PNG) without asking.

⚠️ The skills rely on Data Studio's **internal, undocumented API**: it can change without notice. `datastudio-reader/references/internal-api.md` describes what the script relies on and what to check when it breaks.

⚖️ Reading a report through this internal API is a grey zone of Google's terms (no reverse engineering of the Service or its components, no use "in a manner not authorized by Google"). The skill records what was checked and when, in its "Terms of use" section: read it before using the skills, and use them at your own risk.

### Tests

```
node --test tests/datastudio-reader/test_datastudio_reader.mjs
```

The tests run the script blocks of `datastudio-reader/SKILL.md` against a fake report (null values, comparison, totals, outputs, disabled download) and check that the annotated source in `references/` still matches them. Run them after any change to the script, and change both copies.

### Tested against

Three real reports (November 2026), signed in and anonymous (unlisted link): advertising and web analytics data sources, blends and calculated fields, scorecards, tables, bar and pie charts.
