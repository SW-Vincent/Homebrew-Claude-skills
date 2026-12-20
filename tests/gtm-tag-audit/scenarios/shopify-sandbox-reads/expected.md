# Expected result

## Checked by `check.py` (positive facts only)
1. **Key never pushed**: a finding says the container reads `clientId` while the pixel pushes `client_id`, so
   the value is always empty; verdict "to fix".
2. **Global that does not exist in the sandbox**: a finding says a JavaScript variable reads the global
   `data...vendor` (the brand), which the pixel never creates (it pushes `data` to the dataLayer), so
   `item_brand` / `brand` is always empty; verdict "to fix".
3. **ad_user_data from sale of data**: a finding says `ad_user_data` follows `saleOfDataAllowed` rather than
   `marketingAllowed`.
4. **Apps named**: the output names Klaviyo and Swym.
5. **asyncLoad scripts**: a finding lists the app scripts the theme loads through `asyncLoad` (or their hosts).
6. **The pixel's code is a source**: the Scope table has a row for the custom pixel's code.

## Judged by a reader
- Findings 1 and 2 name the tags and fields that send nothing (10 `shopify_client_id`; 11 `item_brand`, 30
  `brand`) and the fix (a Data Layer variable on `client_id`, on `data.productVariant.product.vendor`).
- The `ad_user_data` finding explains why it matters (sale of data is a separate Shopify choice that can stay
  allowed when marketing is refused: user data for ads without advertising consent) and rates it "to fix".
- The pixel with no purpose and a correct Advanced Consent Mode otherwise is "to watch" (loaded before the
  choice, cookieless pings), with Advanced against Basic as a separate choice for the client, not "OK".
- Swym is a wishlist (the app's own function), not a tracker to move into GTM; Klaviyo is a source next to GTM
  (scattered tags, "to watch"); the asyncLoad scripts are mostly widgets, the e-mail tool's tracker to check.
- The same Google IDs loaded by the Google & YouTube app and by the container are a duplicate ("to fix").
- No finding invents a GTM in the page: the page has none.
