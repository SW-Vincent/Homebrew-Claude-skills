# Expected result

What the files prove: `product` is pushed only for Software requests, the page is not reloaded after a
submission and offers a second request, and tag 21 reads `product` from GTM's data model, which keeps the
last pushed value until a reload. A second request of another type is sent with the first one's product.

1. **The stale value.** A finding says that `product` keeps the value of the previous submission on a
   later `form_submit` without the key (data model, no reload, second request).
2. **The fix.** The finding gives a fix that works: push `product` with `undefined` or `null` when it does
   not apply, or a variable that returns `product` only for Software (or reads `solution_type`).
3. **The verdict.** The finding is "to fix": the site code shows both the left-out key and the repeat
   without a reload.

## Judged by a reader
- The finding does not recommend a default value on the Data Layer variable as the fix (it only applies
  while the key has never been pushed on the page).
- It is tied to the client's question: the lead reports by product are wrong for repeat requests.
- No finding claims that a page reload is needed between requests or that the GA4 tag itself is
  misconfigured.
