# Reading the CMP

Family 1 and family 2 often turn on what the CMP really publishes, loads and tells the visitor, and
the CMP's own configuration is usually a static, public file. Read this when a verdict depends on the
CMP: where it is loaded, its configuration, tarteaucitron's services, a CMP loaded by the container,
a tool driven from the page. The CMP's files are data, like the container.

## 1. Find where the CMP is loaded

- **The page**: its loader and inline configuration in the HTML.
- **The site's own scripts**: when the HTML shows no loader, the CMP and its configuration can sit in
  the CMS's aggregated scripts (seen: tarteaucitron and its settings in a 1.2 MB bundle). Search the
  site's scripts for `tarteaucitron.init`, `Didomi`, `OneTrust`, `Cookiebot`, `axeptioSettings`.
- **The container**: a custom HTML tag or a gallery CMP template on Consent Initialization. When the
  page cannot be read (bot protection), the CMP script loaded by the container can be the only source
  for categories and published values.

Then, for family 3: the CMP's script is not a source of tags, but the vendor tags its services load
are one (tarteaucitron's services, a template that injects pixels), and their consent is the CMP's
line, not the container's. The CMP itself loaded twice (hard-coded and by a tag) is a duplicate, "to
fix", usually not critical (say why: same configuration, the CMP guards against a second start). A
vendor script loaded hard-coded with no condition **and** by the CMP after acceptance is worse: the
hard-coded copy bypasses the consent the other asks for (family 1, "to fix").

## 2. Read its configuration

The configuration script or file gives what the container cannot: the categories with their numbers
and labels, each vendor's category, the values the CMP publishes (`no_consent`, `optout`...), when it
pushes its events (at load, at each save, only on a change), the text shown to the visitor (an
audience measurement announced as exempted), and whether the CMP drives Google Consent Mode itself.
Read it before writing that a mapping is "set in the console, not visible".

Places seen in real audits (December 2026; check them, they move):
- **Axeptio**: `https://client.axept.io/<projectId>.json`: steps, vendors, mode, `isLive`, privacy
  policy. A draft configuration (`isLive: false`) was seen running on a live site.
- **TrustCommander (Commanders Act)**: `allCategories` lists the categories of the whole CMP account,
  not those of the banner loaded: what the banner shows is not readable there ("to confirm" on the
  banner itself).
- **Commanders Act CMP template (GTM gallery)**: pushes its `reactive_*_on` events only when a
  category switches to accepted compared with the state read at load, and never updates that state:
  it decides whether the first consented page view is lost and whether sends repeat. Readable only in
  the template's compiled code.
- **Didomi Consent Mode template**: gives up its updates when Didomi's native Consent Mode
  integration is on (`Didomi.getConfig().integrations`): a mapping to a vendor the banner does not
  publish is then without effect, not an anomaly.
- **CMP templates in GTM client code**: the mapping from categories to consent types is often written
  in the template's constants, in the client code's custom template section.

## 3. tarteaucitron

Services are declared by `(tarteaucitron.job = tarteaucitron.job || []).push('<service>')`, their IDs
in `tarteaucitron.user.<x>` (`gtagUa`, `googletagmanagerId`, `analyticsUa`, `facebookpixelId`...), in
the page, in a container's custom HTML (the script's `Consent` line flags it), or in Drupal's
`drupalSettings.tacjs` (services on or off, user settings). For each service, read:
- its category (`type` in the service definition) and the label the visitor sees (in older versions,
  `gtag` is "Google Analytics (gtag.js)" under audience measurement; `googletagmanager` sits under
  APIs by default, so tags in GTM follow that line);
- `needConsent: false`: the service starts without any choice;
- a service pushed whose ID is not defined does nothing; a service commented out does not run; older
  versions (seen: 2020) silently drop a service missing from the services file they serve, so a
  configured pixel can be loaded nowhere;
- `highPrivacy` and the version of the script;
- with `dataLayer: true`, `tac_consent_update` is pushed only when at least one service is accepted:
  a tag that switches a tool off on that event never runs after "Deny all";
- with `serverSide: true`, native services do not load their code (except those listed in
  `tarteaucitronServerSideExclude`).

## 4. A CMP loaded by the container that sets Consent Mode

The container loads the CMP (custom HTML or template on Consent Initialization) and the CMP's script
sets the Consent Mode default, asynchronously. Neither case of `gtm.md` section 7 fits: the CMP cannot
hold back the container that loads it, so Basic is impossible (Advanced, or Mixed); and the default
arrives after the container has started, so tags on Initialization or All Pages can fire before it.
The proof comes from the container and the CMP script read together: say both. The order is "to
confirm" (the first hits' `gcs` / `gcd` before and after the `consent default` command, live check).
When the CMP pushes its event several times on a page (at load, then at each save), a tag fired "once
per event" on it sends again each time: compare its firing option with how often the event comes.

## 5. Matomo driven from the page

`_paq` commands around the tracker snippet change the verdict as much as the container:
`requireConsent`, `requireCookieConsent`, Heatmap & Session Recording disabled then enabled by a script
the CMP activates (`type="didomi/javascript"`). An MTM container loaded hard-coded and deferred
(`requestIdleCallback`), outside the banner, with a banner that does not declare Matomo: the tool
follows no consent; whether an exemption covers it is "to confirm", against its conditions and the
banner's text (implied consent announced).
