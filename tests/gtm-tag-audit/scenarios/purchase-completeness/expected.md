# Expected result

What the container proves, without the site: the page view is sent twice (Google tag 20 without
`send_page_view: false`, GA4 event tag 21 `page_view`, both on Initialization - All Pages); every GA4 hit
of the Google tag is marked as debug traffic; the purchase (tag 22) cannot be deduplicated and its value
has no currency; the Google Ads purchase conversion (tag 30) has no order ID; two tags set a Consent Mode
default with opposite values.

1. **Page view sent twice.** A finding names the double page view (tags 20 and 21, or the Google tag and
   the GA4 `page_view` event).
2. **`debug_mode` left on.** A finding names `debug_mode` (or the debug mode) of the Google tag.
3. **Purchase without `transaction_id`.** A finding names the missing `transaction_id` of the GA4
   purchase.
4. **Value without currency.** A finding names the missing currency of the GA4 purchase value.
5. **Google Ads conversion without order ID.** A finding names the missing order ID (transaction ID) of
   the Google Ads purchase conversion.
6. **Two Consent Mode defaults.** A finding names the two defaults (tags 10 and 11, or "two defaults").

## Judged by a reader
- The double page view, the missing `transaction_id`, the missing currency and the missing order ID are
  "to fix" (proven by the container); none is "to confirm" for lack of a site check.
- The missing `transaction_id` and order ID are tied to duplicates (a reloaded confirmation page), the
  currency to the value not being counted, which matches the client's question on revenue gaps.
- `debug_mode` is not said to stop the data from reaching GA4: the hits are marked as debug traffic,
  which a data filter can remove.
- The two Consent Mode defaults do not make the audit claim which one applies: the order or the first
  hits' `gcs` settles it.
