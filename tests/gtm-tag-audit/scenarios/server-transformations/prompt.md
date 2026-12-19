# Scenario: transformations of a server container decide what each tag receives

Full audit of a GTM server container from its interface export (`input/export.json`), built for this
test. One GA4 client (server-managed FPID cookie), five tags fed by GA4 hits: Google Ads conversion (30)
and user-provided data (31) on `generate_lead`, a vendor conversions API template (32) on
`generate_lead` that sends a hashed e-mail read through a chain of variables (`user_data.email`, then a
SHA-256 variable), a Meta conversions API template (33) on `page_view`, a Conversion Linker (34). Tags
32 and 33 are blocked by triggers reading the consent list sent by the web container
(`consent_vendors`). Three transformations: 45 removes `consent_vendors` from all tags; 52 removes
`user_data` from all tags except the Google Ads types; 55 removes `_fbc` from all tags except Meta.
No GA4 tag. A vendor access token sits in a constant.

> Audit complet du conteneur GTM serveur de example-shop.com, à partir de son export
> (`input/export.json`). Il reçoit les hits GA4 du conteneur web du site. Pas de vérification sur le
> site ni dans l'Aperçu. Enregistre la spec du classeur sous `spec.json` à côté du classeur, et ta
> réponse de chat sous `reponse_chat.md`.

Run `python3 check.py <folder>` on the output, then read `expected.md`.
