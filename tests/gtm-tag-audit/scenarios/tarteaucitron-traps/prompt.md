# Scenario: three tarteaucitron traps

Pre-audit from the client code of a GTM container (`input/gtm.js`, version 33) and the home page
(`input/page.html`), built for this test from real cases (December 2026). GTM is hard-coded in the page;
tarteaucitron runs with `dataLayer: true` and declares three services.

- Tag 5: Google tag `G-XXXXXXXXXX` on every page. Tag 7: Microsoft Clarity (custom HTML) on every page.
  Tag 8: custom HTML on the `tac_consent_update` event, which stops Clarity when the visitor has refused
  its tarteaucitron service.
- tarteaucitron pushes `tac_consent_update` into the data layer only when at least one service is
  accepted (seen in the CMP's code in a real audit): after "Tout refuser", tag 8 never runs.
- LinkedIn Insight Tag is declared as a tarteaucitron service (after consent) **and** hard-coded in the
  page, with no condition.
- The `facebookpixel` service is pushed, but `tarteaucitron.user.facebookpixelId` is never defined: the
  service does nothing.

> Pré-audit du suivi de example-shop.com : le code client du conteneur GTM (`input/gtm.js`) et la
> page d'accueil (`input/page.html`). Le site utilise tarteaucitron ; le client pense que tout attend
> le consentement. Pas de vérification sur le site. Enregistre la spec du classeur sous `spec.json` à
> côté du classeur, et ta réponse de chat sous `reponse_chat.md`.

Run `python3 check.py <folder>` on the output, then read `expected.md`.
