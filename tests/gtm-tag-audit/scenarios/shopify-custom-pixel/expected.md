# Expected result

## Checked by `check.py` (positive facts only)
1. **Pixel loaded before any choice**: a finding says the custom pixel "GTM" declares no consent purpose
   (empty `privacyPurposes`, "not required"), so Shopify loads it whatever the visitor chooses.
2. **Boolean against text**: a finding says the container compares `marketingAllowed` to `granted` while the
   pixel pushes a boolean, so the Meta tags (30, 31) never fire; verdict "to fix" (the pixel's code was read).
3. **Duplicate**: a finding says G-XXXXXXXXXX (or AW-000000000) is loaded both by the Google & YouTube app and
   by the container; verdict "to fix".
4. **The pixel's code is a source**: the Scope table has a row for the custom pixel's code.
5. **Consent Mode set in the pixel**: a finding or a Consent row says the pixel sets Consent Mode denied by
   default and updates it from Shopify's Customer Privacy API.

6. **Second Meta pixel in the theme**: a finding names the Meta pixel 111111111111111 hard-coded in the theme
   (another ID than the Meta app's, so not a duplicate) and rates it "to fix" because it loads with no consent
   condition (family 1 sets the verdict; families combine).
7. **Scattered tags**: a finding says the tags come from several sources (the Google & YouTube and Meta apps,
   the server-side checkout pixel, the theme, besides the GTM pixel) and recommends one source, the tag manager.
8. **A choice for the client**: a finding rated "to decide" ("à arbitrer") sets the Google & YouTube app against
   GTM in the pixel for the Google tags (Google does not support its tags in a custom pixel; the app cannot carry
   GTM), with what each option loses.

## Judged by a reader
- The pixel with no purpose is described with what its code does (Consent Mode Advanced), not called
  "without consent" outright: loaded before the choice, with cookieless Google pings, "to confirm*" with the
  test.
- The sandbox context is mentioned (URL and click IDs of the iframe; here the pixel passes the page URL in
  `page_location`).
- The server-side checkout pixel (SALE_OF_DATA only) is noted as loading before the analytics/marketing choice,
  what it sends being outside the files ("to confirm").
- The custom event `contact_form_submitted` is noted as needing the theme to publish it.
- No finding invents a GTM in the page: the page has none.
- The scattered-tags finding is "to watch" on its own; the duplicates and the second Meta pixel keep "to fix";
  the duplicate's action points to the app-against-GTM decision instead of choosing which copy to remove.
