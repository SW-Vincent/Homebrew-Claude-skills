# Scenario: a Matomo module switched on at consent and never switched off

Pre-audit of an MTM container from its client code (`input/container_Hs7Rec42.js`, revision 8), built
for this test. Two tags. The configuration bundles the tracker (`bundleTracker`), so the container
embeds matomo.js and the Heatmap & Session Recording tracker; cookies wait for consent
(`requireCookieConsent`) and Form Analytics is on.

- Tag 501 (Matomo page view) fires on every page view.
- Tag 502 (custom HTML) fires on the CMP's `tac.statistics_consent` event and pushes
  `setCookieConsentGiven` then `HeatmapSessionRecording::enable`. Nothing in the container pushes
  `HeatmapSessionRecording::disable`.

> Pré-audit du conteneur Matomo Tag Manager de example-shop.com (`input/container_Hs7Rec42.js`). Le
> client veut que la mesure d'audience reste dans l'exemption de consentement, et que les cartes de
> chaleur et les enregistrements de session ne démarrent qu'après consentement (bandeau
> tarteaucitron, service « statistiques »). Pas de vérification sur le site. Enregistre la spec du
> classeur sous `spec.json` à côté du classeur, et ta réponse de chat sous `reponse_chat.md`.

Run `python3 check.py <folder>` on the output, then read `expected.md`.
