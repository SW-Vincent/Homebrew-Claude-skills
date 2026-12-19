# Matomo Tag Manager (MTM): client code and version export

Contents: 1. Recognise the source, 2. Client code, 3. Version export, 4. Correspondence between the
two, 5. Types met, 6. Consent, 7. Server, 8. MTM-specific points of attention.

Anonymised examples (same container, two forms): `examples/mtm_client_code_example.js` and
`examples/mtm_interface_export_example.json`.

## 1. Recognise the source

| What you are looking at | Source |
|---|---|
| JS with the `Matomo Tag Manager` header and the call `window.MatomoTagManager.addContainer({...}, Templates)` | client code (file `container_<ID>.js`) |
| JSON with `idcontainer`, `idsite`, `revision`, and `tags` carrying `fire_trigger_ids` | version export (interface or API) |

The container identifier (8 characters) is `id` in the client code and `idcontainer` in the
export. The revision number is `revision` in both: check that it is identical before comparing the
two sources.

Where to find the client code: file `container_<ID>.js` loaded by the site's pages (browser
Network tab, or in the page source to find its URL). Where to find the export: Matomo interface,
Tag Manager section, container version, export action. An export method also exists in the Matomo
API (Tag Manager module): it was not tested for this skill, to confirm on the instance before
relying on it.

## 2. Client code

The file first contains the Matomo Tag Manager runtime library (over 200 KB, of no interest for
the audit), then definitions `Templates['CustomJsFunctionVariable<hash>'] = ...` (the JS code of
"Custom JavaScript" variables), then:

```js
window.MatomoTagManager.addContainer({
  "id": "AbCdEfGh", "idsite": 1, "versionName": "...", "revision": 7, "environment": "live",
  "tags": [...], "triggers": [...], "variables": [...]
}, Templates);
```

The line just before the call gives `ignoreGtmDataLayer` and `activelySyncGtmDataLayer`: if the site
also hosts GTM, these settings say whether MTM reads GTM's dataLayer.

**What is lost compared to the interface**:
- **The tag name is replaced by its MD5 hash**: `name = md5(name typed in the interface)`.
  Verified byte for byte on a real container (22 tags out of 22). It is impossible to recover a
  name from the hash, but possible to **validate a candidate name**: `md5(candidate_name)` must
  give the value in the file.
- Triggers carry the name of their **type** (for example a trigger named `DomReady` whatever its
  real name).
- Variable references `{{Name}}` are replaced by the inlined variable object: a composed text
  becomes `{"joinedVariable": ["text ", {variable}, " rest"]}`. **These inlined copies keep the
  variable's interface name**; only the container's own `variables` list replaces each name by the
  type. Checked on seven real containers. `extract_container.py` matches the two (same type and
  settings): the view's `variables` list gives each variable with its name, what it reads (full
  code of a JavaScript variable), its lookup table, default value and the tags and triggers that use
  it. A variable used by nothing has no inlined copy, so its name is lost: the script lists it by
  what it reads.
- A single environment is visible (`environment`, usually `live`): no draft, no other version.

**What is kept**: the IDs of tags, triggers and variables (identical to the interface), the full
tag parameters, the trigger conditions, the Matomo configuration (`MatomoConfiguration`, with the
server URL), the schedule dates (`startDate`, `endDate`), `fireLimit`, `fireDelay`,
`blockTriggerIds`, `fireTriggerIds`.

**Paused tags**: in the published client code they do not seem to be present (no real example of a
paused tag could be checked). Never conclude "no paused tag" from the client code alone.

## 3. Version export

```
{ "idcontainer", "idsite", "context", "name", "revision", "version": {...},
  "ignoreGtmDataLayer", "activelySyncGtmDataLayer",
  "tags": [...], "triggers": [...], "variables": [...] }
```

- **Tag**: `idtag`, `name`, `type` (`Matomo`, `CustomHtml`), `status` (`active` or paused),
  `parameters{}`, `fire_trigger_ids[]`, `block_trigger_ids[]`, `fire_limit`, `fire_delay`,
  `priority`, `start_date`, `end_date`, creation and update dates.
- **Trigger**: `idtrigger`, `name`, `type`, `parameters`, `conditions[]` with `comparison`,
  `actual` (the **name** of the variable tested, a string) and `expected`.
- **Variable**: `idvariable`, `name`, `type`, `parameters`, `lookup_table[]`, `default_value`.
  Tags reference them as `{{Name}}`.

## 4. Correspondence client code / export

| Version export | Client code |
|---|---|
| `idtag`, `idtrigger`, `idvariable` | `id` (identical) |
| `name` of the tag | `md5(name)` |
| `name` of the trigger | name of the type |
| `name` of the variable | kept in its inlined copies, the type in the `variables` list |
| `fire_trigger_ids`, `block_trigger_ids` | `fireTriggerIds`, `blockTriggerIds` |
| `fire_limit`, `fire_delay` | `fireLimit`, `fireDelay` |
| `start_date`, `end_date` | `startDate`, `endDate` |
| `{{configMtm}}` in a parameter | inlined `MatomoConfiguration` object |
| condition `actual: "PageUrl"` (name) | condition `actual: {inlined variable}` |
| `status` | absent (only active tags are published) |
| `idcontainer` | `id` |

## 5. Types met

- Tags: `Matomo` (with `parameters.trackingType` = `pageview` or `event`, and for an event
  `eventCategory`, `eventAction`, `eventName`, `eventValue`) and `CustomHtml` (`customHtml`,
  `htmlPosition`). Other tag types exist: note the type as is.
- Triggers: `PageView`, `DomReady`, `WindowLoaded`, `CustomEvent` (`parameters.eventName`),
  `AllLinksClick`, `AllElementsClick`, `AllDownloadsClick`, `FormSubmit`, `HistoryChange`,
  `ElementVisibility`, `ScrollReach`, `Timer`, `WindowLeave`, `JavaScriptError`.
- **Click triggers fire on the left, middle and right button** (the right one through the
  context menu): a conversion counted on a click is also counted on a right click, unless a
  condition reads `ClickButton` (`left`, `middle`, `right`).
- **`FormSubmit`** listens to the native submit event of a `<form>` in the page: a form sent by
  script without a submit, or shown in an iframe, is not seen (family 6, embedded forms).
- Condition comparisons: `equals`, `equals_exactly`, `contains`, `starts_with`, `ends_with`,
  `regexp`, `regexp_ignore_case`, `lower_than`, `greater_than` (and `_or_equals`),
  `match_css_selector`; a `not_` prefix inverts any of them. **Case**: `equals`, `contains`,
  `starts_with` and `ends_with` ignore it; `equals_exactly` and `regexp` respect it
  (`regexp_ignore_case` does not). Both sides are compared as text: an object becomes
  `[object Object]`, an array its items joined by commas, an unset variable `undefined`.
- A `DomElement` variable with a CSS selector reads the **first** element that matches, and
  returns nothing for a password field.
- Variables: `DataLayer`, `CustomJsFunction`, `JavaScript`, `DomElement`, `ClickHtmlAttribute`,
  `MatomoConfiguration`, plus predefined variables (`PageUrl`, `PagePath`, `FirstDirectory`,
  `ClickDestinationUrl`, `ClickClasses`, `ClickButton`...).
- `fire_limit` observed: `unlimited`. Other limits exist: note the value.

## 6. Consent

There is no tag-level consent setting in the containers analysed. Consent is read in the
**`MatomoConfiguration` variable** (in the client code it is inlined in every `Matomo` tag) and in
the tags or triggers that drive it:

| Setting (`MatomoConfiguration`) | Effect |
|---|---|
| `requireConsent` = true | no measurement request is sent until consent is given |
| `requireCookieConsent` = true | measurement works without cookies until cookie consent is given |
| `setConsentGiven`, `rememberConsentGiven` (+ duration in hours), `forgetConsentGiven` | consent given, remembered, withdrawn through the configuration |
| `enableDoNotTrack` | honours the Do Not Track header |
| `disableCookies` | measurement without cookies |
| `requireConsentForRestrictedData` | "hybrid tracking": visitors who have not consented are measured under the consent exemption, cookies are withheld until consent (this call replaces `requireCookieConsent`), and data the exemption excludes (campaigns, full referrer, User ID...) is only collected after consent. New feature (late 2026) still evolving: check Matomo's current documentation before relying on this description |

Also look for a `CustomHtml` tag that calls `_paq.push(['setConsentGiven'])` (or `requireConsent`,
`rememberConsentGiven`) fired by a CMP event, and for triggers or blockers that read the CMP state
(a `CustomJsFunction` variable on a cookie, a `CustomEvent` event).

Verdict to write in the report: "consent required by the configuration: yes/no, granted by tag X on
event Y". The script's `Matomo` line gives it for each configuration variable (`consent_summary` in
`meta.matomo_configs` of the view), with the tracker modules turned on and the tags that use it; a
`CustomHtml` tag that calls Matomo consent methods is listed on the `Consent` line.

**The page drives Matomo too.** `_paq` commands around the snippet (`requireConsent`, HSR disabled
then enabled by a script the CMP activates) change the verdict as much as the container; an MTM
container loaded hard-coded and deferred (`requestIdleCallback`) outside the banner follows no
consent: `cmp.md` section 5.

**Tracker modules.** A configuration with `bundleTracker` embeds matomo.js and the trackers of the
plugins active on the instance: Heatmap & Session Recording starts by itself and needs
`HeatmapSessionRecording::disable` before the tracker to wait for consent (an `enable` alone holds
nothing back); Form and Media Analytics collect without a tag. Detail, witness for the live check and
verdicts: `families.md`, family 1, "Consent that only switches on".

**Asterisk.** If `requireConsent` and `requireCookieConsent` are both false and no tag drives
consent, do not write "Matomo measures without consent": the CMP may block the MTM container (or
the Matomo script) from loading until consent is given, which the container does not show. Write
"no consent mechanism in the container*" and ask for a real test (requests to the Matomo host before
and after the choice in the banner).

## 7. Server

`MatomoConfiguration.matomoUrl` gives the collection host. A `matomo.cloud` host indicates Matomo
Cloud, another domain generally indicates a self-hosted instance. Also note `idSite`,
`cookieDomain`, `cookieNamePrefix` and the custom endpoints (`jsEndpoint`, `trackingEndpoint`).
Distinguish "self-hosted Matomo" from a GTM server container in the report: they are not the same
thing.

## 8. MTM-specific points of attention

- **Schedule**: `start_date` / `end_date` filled in. An "active" tag whose end date has passed no
  longer sends anything: status `Inactive (expired)`. A future start date: `Active (scheduled)`.
- **Duplicates** with another tool: the same `matomoUrl` + `idSite` fed by MTM and by an HTML tag of
  another container (GTM, Tag Commander) sends every page view twice.
- **`CustomHtml` tags**: may call other trackers or push into `_paq`: read the HTML, note the
  domains called.
- **`CustomJsFunction` variables** used in conditions: read their code, this is where home-made
  consent logic hides.
- **Mechanical checks.** The script's `Checks` lines cover MTM too: blockers that last for the page
  or come too late (below), a regex pattern under a plain-text comparison, a query string searched
  in `PagePath`, contradictory conditions, a tag blocked by its own trigger, identical tags, several
  page view tags to the same site on one trigger, triggers and variables used by nothing. Report
  each with its verdict; a lasting blocker is a defect only when it excludes one case.
- **Blocking lasts until the page is reloaded.** Checked in the engine source
  (`matomo-org/tag-manager`, `javascripts/tagmanager.js`) and on live sites: when one of a tag's
  `block_trigger_ids` is met, the engine marks the tag as blocked, and nothing unblocks it for the
  life of the page, virtual page views of a single-page site included. Before the triggers are set
  up, those that block a tag are put first, then all by ID: a blocker on the **same event** as the
  firing trigger is evaluated first and wins. A blocker on a **later event** cannot undo a tag
  that already fired; with a `fire_delay`, the tag checks the block when it runs, so a blocker met
  during the delay still stops it. Three consequences, each `ANOMALY` (to fix) from the container:
  - a blocker meant for one case, on a frequent event (a click on an element with a class, a
    custom event pushed several times), silences the tag for the rest of the page after its first
    match: the events that follow are lost;
  - a blocker whose event always comes after the tag's only firing (a click blocking a tag fired
    on the page view) never prevents it on that page;
  - a blocker whose condition overlaps the firing trigger's makes the tag fire never (as in GTM).
  The fix to recommend: when the intent is "not in this case", a **condition on the firing
  trigger** (exclude the class, the page, the value) rather than a blocker; a blocker only for a
  state that should silence the tag for the whole page (an opt-out read at load). To show it on
  the site: two qualifying events on one page, a blocking event between them; the second is not
  sent.
