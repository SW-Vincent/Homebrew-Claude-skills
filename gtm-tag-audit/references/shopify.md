# Shopify stores: tags in pixels, consent through the Customer Privacy API

Read this when the site is a Shopify store (`cdn.shopify.com`, `Shopify.shop`, `webPixelsConfigList` in the
page), and in particular when GTM is not in the page HTML. On Shopify, where a tag runs and which consent
holds it are decided by Shopify's pixel manager, not only by the container.

## 1. What changes on Shopify

- **Pixels.** Tags are added in Settings > Customer events: *app pixels* (installed by an app, strict sandbox,
  or `OPEN` for some vendors' apps such as Google & YouTube) and *custom pixels* (code pasted by the merchant,
  run in a "lax" sandbox: an iframe on the shop's own origin, which reads the page's cookies). Pixels load on
  the storefront, the checkout, the thank-you and order status pages, and customer accounts.
- **The checkout is reached only through pixels.** `checkout.liquid` and the additional scripts of the
  thank-you and order status pages are gone (2024–2026): any tag that measures the checkout runs in a pixel.
  GTM can still sit in the theme for the storefront: then there are two contexts (section 2).
- **Each pixel declares the consent purposes that hold it** (`privacyPurposes`: ANALYTICS, MARKETING,
  PREFERENCES, SALE_OF_DATA). In regions where the merchant requires consent, a pixel loads only once these
  purposes are granted. **Empty purposes ("not required") = loaded whatever the visitor chooses**; SALE_OF_DATA
  alone does not wait for the analytics/marketing choice either.
- **The Customer Privacy API** (`window.Shopify.customerPrivacy`, booleans `analyticsProcessingAllowed`,
  `marketingAllowed`, `preferencesProcessingAllowed`, `saleOfDataAllowed`, event `visitorConsentCollected`) is
  what Shopify's pixels and apps obey. A consent tool drives the pixels only if it writes to it
  (`setTrackingConsent`). Inside a pixel the same values come from `init.customerPrivacy` and
  `api.customerPrivacy.subscribe('visitorConsentCollected', …)`; the storefront's event uses other keys
  (`analyticsAllowed`, `preferencesAllowed`): reading one API's key on the other's object gives `undefined`.
- **The sandbox context.** A pixel sees what Shopify passes it: no DOM, no automatic clicks, scrolls or form
  submissions (they must be published as custom events by the theme), and URL, referrer and click IDs of the
  iframe unless the code takes them from the event (`event.context.document.location`). Google states that
  Google tags in a custom pixel are not a supported implementation.

## 2. Read the page and the pixels' code

```
curl -sSL -o page.html "https://<shop>/"
python scripts/read_shopify.py page.html                 # pixels, purposes, Google app IDs, consent tool,
                                                         # and the address of each custom pixel's code
curl -sSL -o pixel-<id>.html "<code address printed>"    # one per custom pixel that matters
python scripts/read_shopify.py page.html --pixel pixel-<id>.html [--view view.json]
```

The code of a custom pixel is public: it is served at its sandbox address
(`https://<shop>/web-pixels@<version>/custom/web-pixel-<id>@<scriptVersion>/sandbox/modern/`, also visible in
the page's frames). It is a source of the audit like the container: it decides which GTM loads, which events
are pushed to the dataLayer and in what form, and how consent reaches the container. Read it before judging
the container's consent conditions. **In the workbook**, the pixel's code and the page each get a row of the
source table next to the container (platform "Shopify", container "custom pixel <id> (<name>)", version
"script <scriptVersion>", source "Pixel code"; the page as "Page HTML"). App pixels and asyncLoad scripts are
not sources read: they go in the findings (family 3), with their app and purposes.

What the script gives, from the page and the pixel's code:
- each pixel, its purposes and sandbox; the app behind an app pixel, by its app ID (the same in every shop:
  Google & YouTube, TikTok, Klaviyo, Swym) or else by its configuration keys ("to confirm"); an app it cannot
  name is "vendor to identify, app N";
- the **apps loaded by the theme's `asyncLoad`** (Script Tag API, e.g. reviews, Instagram feeds, email tools):
  plain scripts on window load, outside the pixel sandbox and Shopify's consent purposes, so each one handles
  consent itself or not. Mostly widgets; list them as sources and say which ones track;
- in the pixel's code: the dataLayer keys it pushes, by event, the globals it creates, and **which API boolean
  each Consent Mode type follows** (`ad_user_data <- marketingAllowed`...).

With `--view`, it cross-checks the container:
- the same Google ID loaded by the Google & YouTube app and by the container, the page or a pixel; the same
  vendor ID (Meta pixel ID, TikTok pixel code...) loaded by its app and elsewhere; the same vendor loaded by its
  app and elsewhere with another ID (scattered, not a duplicate);
- the sources that load tags (family 3: more than one is scattered; app pixels serving the app itself, such as
  a wishlist, or whose vendor is not identified are listed apart: they cannot move to a tag manager, but their
  purposes still count);
- **what the container reads that the pixel never creates.** In the sandbox, the container sees only the keys
  the pixel pushes and the globals it creates: no page globals (`Shopify`, `meta`, `ShopifyAnalytics`), no
  theme dataLayer. A Data Layer variable on a key never pushed (`clientId` while the pixel pushes `client_id`),
  or a JavaScript variable on a global the pixel never creates (often a key it pushes, `data`, read as a global),
  is always undefined: every tag that sends it sends nothing in that field;
- a consent value the container compares to `granted` while the pixel pushes a boolean.

Constant variables are resolved, so an export (`{{GA4 ID}}`) is cross-checked like client code. Shopify's own
pixels (`shopify-...`) are only counted: they carry no vendor to audit.

## 3. Where the tags are placed (axis 1)

| Case | Signature | What to analyse |
|---|---|---|
| **GTM in a custom pixel, whole site** | custom pixel (often named "GTM") subscribed to `page_viewed` and product events; no GTM in the page | read its code; empty purposes = loaded before any choice; sandbox URL and click IDs; clicks and forms only through published custom events |
| **Hybrid: GTM in the theme + a pixel for the checkout** | GTM in the page (or injected by a script) **and** a custom pixel subscribed to `checkout_*` events, or loading GTM only on `/checkouts/` | two contexts: consent, Consent Mode and duplicates to check in **each**; a pixel that also publishes `page_viewed` doubles the page views |
| **Checkout dataLayer pixel for server-side tagging** | custom pixel named after Elevar, Addingwell, Stape, "checkout dataLayer"; calls the vendor's domain | no web GTM in the checkout: what the server relays is not visible (asterisk); check the consent the pixel passes on |
| **App pixels next to GTM** | Google & YouTube app (`google_tag_ids`), Meta, TikTok, Pinterest, Klaviyo apps, tags hard-coded in the theme, app scripts in the theme's `asyncLoad` | family 3: each app or theme tag is a source next to GTM (scattered, "to watch"); the same ID twice is a duplicate ("to fix"); the app's configuration in the page proves it is installed |
| **Migrated pixels** | "Google Analytics tag (migrated)", "Meta pixel (migrated)", created by Shopify from old scripts | often forgotten next to the app or GTM: scattered, often duplicates |
| **Headless storefront** | no pixel configuration on the storefront page | the storefront is outside Shopify; its pixels show only in the checkout |

The Google & YouTube app declares no purpose: it loads before any choice and relies on Consent Mode, which
it sets from the Customer Privacy API. Describe it as such; its behaviour is confirmed by the live check.

## 4. Which consent tool decides (axis 2)

| Case | Signature | What is at stake |
|---|---|---|
| **Shopify's banner** | `#shopify-pc__banner`, `shopifycloud/privacy-banner` | it acts only on the Customer Privacy API: pixels by their purposes, Consent Mode for the Google app. **GTM in the theme or a pixel with empty purposes is not held** unless its own code reads the API |
| **A Shopify CMP app** (Pandectes, Consentmo…) | the app's settings in the page, Consent Mode default per region in the dataLayer | usually wired to the API; check that the GTM pixel receives the choice (`visitorConsentCollected`, or a custom event the app publishes) and that Consent Mode is set in **each** context |
| **An external CMP wired to the API** | Axeptio, Didomi, OneTrust… and `setTrackingConsent` in the page | two circuits to keep consistent: the CMP for the theme's tags, the API for the pixels; a checkout pixel may read the CMP's cookie itself (it can: same origin) |
| **An external CMP not wired, or reloaded in the pixel** | no `setTrackingConsent`; the pixel loads the CMP's SDK | without writing to the API, Shopify keeps the region's default: pixels with purposes stay blocked after an acceptance in consent regions, and run despite a refusal elsewhere; a pixel with empty purposes must handle consent itself |

## 5. Verdicts

- Pixel with empty purposes (or SALE_OF_DATA only) that loads GTM or a vendor: loaded before any choice in
  consent regions: "to confirm*", with the test (network requests from the sandbox before the choice). When
  its code sets Consent Mode denied by default and updates each type from the matching API boolean (Advanced,
  described as such) and the container's tags wait for the consent value it pushes, the code is sound but
  Google tags still send cookieless pings before the choice: "to watch" (OK needs the live check), and
  Advanced against Basic is a separate "to decide" for the client (family 2).
- A Consent Mode type set from another boolean than its own (the script's mapping line): "to fix" when the
  pixel's code was read. The usual case is `ad_user_data` (or another `ad_` type) set from `saleOfDataAllowed`
  alone: sale of data is a separate Shopify choice (sharing with third parties, an opt-out in some regions),
  so it can stay allowed when marketing is refused, and user data then goes to Google Ads (enhanced
  conversions) without advertising consent. `marketingAllowed && saleOfDataAllowed` is stricter and sound.
- A container variable that reads a key or a global the pixel never creates: "to fix", naming the tags and
  fields that send nothing (and the key the pixel pushes instead, when the script finds a near match).
- Google tags (GA4, Google Ads) running in a custom pixel: Google states this is not a supported
  implementation (no support, possible losses: URL and click IDs of the sandbox, Preview mode, enhanced
  conversions, cross-domain): "to watch". Google recommends its Google & YouTube app, which cannot carry GTM
  and handles custom events poorly; many practitioners keep GTM in the pixel, notably with server-side
  tagging. App against GTM is "to decide", its own finding, with what each option loses; the duplicate or
  scattered-tags findings point to it rather than choosing for the client.
- Consent value compared in the wrong form (container `equals granted`, pixel pushing a boolean), or a key read
  on the wrong API object: the condition never matches: "to fix" when the pixel's code was read, "to confirm"
  otherwise (ask for the code, or download it).
- Same ID from an app and from GTM, the theme or a migrated pixel: "to fix"; which copy to remove may
  depend on the app-against-GTM decision: say so.
- A consent tool that does not write to the Customer Privacy API while pixels hold on purposes: "to confirm",
  test by accepting, then checking `Shopify.customerPrivacy.marketingAllowed()` and the pixels' requests.

## 6. Live check

The sandboxes are iframes `…/web-pixels@…/sandbox/modern/` (custom pixels) and web workers (strict app pixels):
in Playwright, the requests of a custom pixel come from its frame; a strict app pixel's requests may be
attributed to the page. Read `Shopify.customerPrivacy` before and after the choice, and the dataLayer **of the
pixel's frame** (not the page's) for what GTM receives. The workspace's egress country decides whether
Shopify asks for consent: say which one the test ran from.
