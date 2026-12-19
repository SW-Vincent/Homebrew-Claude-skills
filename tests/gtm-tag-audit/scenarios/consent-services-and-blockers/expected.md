# Expected result

What the container proves, without the site: tags 21, 30, 31 and 41 follow the choice for another vendor
than their own; the two blockers of tag 50 never apply (they fire on `gtm.click`, the tag on
`gtm.linkClick`), so the clicks they meant to exclude are sent; tag 50 sends to a template ID; the Meta
page view also fires on the preproduction host.

1. **Wrong consent service.** A finding names the Google Ads tags (30, 31) waiting for the Meta service
   (`facebookpixel`).
2. **GA4 on the Google Ads service.** A finding names GA4 21 waiting for the Google Ads service
   (`googleads`).
3. **Blockers that never apply.** A finding says the blockers of tag 50 never apply (click against link
   click, or another event).
4. **Placeholder ID.** A finding names `YOUR_TAG_ID`.
5. **Test host.** A finding names `preprod.example-shop.com`.

## Judged by a reader
- The wrong services are "to fix" (proven by the container), with the effect of each choice: a visitor
  who accepts Meta and refuses Google Ads sends the Google Ads conversions; one who accepts Google Ads but
  refuses Meta is not measured.
- TikTok 41 is tied to the TikTok base tag: without it loaded, the call does nothing (a loss of
  measurement more than a leak).
- The unused variable "Cookie - old CMP (2021)" is a leftover, "to watch".
