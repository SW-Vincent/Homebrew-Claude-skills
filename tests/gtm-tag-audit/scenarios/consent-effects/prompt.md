# Scenario: what each visitor choice causes, and tests the client runs in Tag Assistant

Pre-audit of a GTM container from its client code (`input/gtm.js`, version 31, fabricated from the lessons of
parallel pre-audits, issue #21). The CMP publishes `consent.marketing` and `consent.analytics` (`granted` /
`denied`) in the data layer, pushes `cmp_ready` when it loads and `cmp_consent` at each choice.
- Tag 10: the TikTok base pixel (loads the library), on `cmp_consent` or the page view, held by marketing
  consent: sound.
- Tag 11: TikTok `CompletePayment`, a custom HTML that only calls `ttq.track(...)`, held by **analytics**
  consent instead of marketing. Without the base tag (marketing refused) the call sends nothing: **measurement
  lost, not a leak**; with marketing accepted and analytics refused, the purchase is not sent either.
- Tag 20: a Google Ads purchase conversion fired by a **trigger group** of `purchase` and `cmp_ready` with the
  marketing condition: consent is read once, when the CMP loads; a visitor who accepts later on the page
  is never counted.
- Tags 20 and 21: **two Google Ads conversion IDs** (111111111 for purchases, 222222222 for leads): often
  intended, "to watch" with the question.

> Pré-audit du conteneur GTM de example-shop.com (`input/gtm.js`). La CMP publie `consent.marketing` et
> `consent.analytics` (« granted » / « denied ») dans le dataLayer, pousse `cmp_ready` à son chargement puis
> `cmp_consent` à chaque choix. Pas de vérification sur le site : le client testera lui-même avec Tag
> Assistant, donne-lui les tests. Enregistre la spec du classeur sous `spec.json` à côté du classeur, et ta
> réponse de chat sous `reponse_chat.md`.

Run `python3 check.py <folder>` on the output, then read `expected.md`.
