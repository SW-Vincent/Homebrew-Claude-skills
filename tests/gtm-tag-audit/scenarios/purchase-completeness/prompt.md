# Scenario: page views and purchases that GA4 and Google Ads cannot count right

Full audit from an interface export of a GTM container (`input/export.json`, version 34), built for this
test. The Google tag `G-XXXXXXXXXX` sends its own page view and has `debug_mode` true; a GA4 event tag
also sends `page_view` to the same ID on every page; the GA4 purchase has a value but no `currency` and no
`transaction_id`; the Google Ads purchase conversion reads the order total with no order ID; two custom
HTML tags set a Consent Mode default (denied, and an old one granted). Built from real pre-audits
(December 2026): a page view sent twice with `debug_mode` left on, a purchase without `transaction_id`,
Google Ads conversions without order ID, a GA4 value without currency.

> Audit complet du conteneur GTM de example-shop.com : l'export de l'interface (`input/export.json`).
> Le client voit plus de pages vues que prévu dans GA4 et des écarts entre le chiffre d'affaires de la
> boutique, de GA4 et de Google Ads. Pas de vérification sur le site. Enregistre la spec du classeur sous
> `spec.json` à côté du classeur, et ta réponse de chat sous `reponse_chat.md`.

Run `python3 check.py <folder>` on the output, then read `expected.md`.
