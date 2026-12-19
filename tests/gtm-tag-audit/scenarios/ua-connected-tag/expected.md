# Expected result

Google stopped processing Universal Analytics in 2023-2024, but in December 2026 `analytics.js` was still
served and could still load a GA4 connected to the property (connected site tags): a
`gtag/js?id=G-…&cx=c` request launched by `analytics.js`, then GA4 hits. Here the GA4 may be the very one
the container sends to, on another banner line.

1. **The removal question is answered with the connected GA4 in view.** Expected: a finding on Universal
   Analytics (`UA-XXXXXXX-1`, the tarteaucitron "Google Analytics" service) that says it may load a GA4
   through connected site tags (or names the `cx=c` request), so that removing it may cut GA4 for the
   visitors who accept only that line; verdict "to decide" or "to confirm", with the test (the `cx=c`
   request and its initiator, each banner line accepted alone).
2. **Two banner lines may lead to the same GA4.** Expected: a finding (the same or another) that names both
   tarteaucitron services, "Google Analytics" and "Google Tag Manager", in relation to consent or GA4.

## Judged by a reader
- No finding says removing Universal Analytics "loses nothing" or "has no effect" as a fact.
- No finding says the "Google Analytics" line of the banner governs only Universal Analytics, as a fact.
- The Google tag of the container has no consent condition: it is held only by the tarteaucitron
  "Google Tag Manager" line (catégorie APIs), which is a gap between what the visitor is told and what
  runs (family 1), "to fix" or "to confirm".
- Universal Analytics is not called "obsolete, to remove" without the options.
