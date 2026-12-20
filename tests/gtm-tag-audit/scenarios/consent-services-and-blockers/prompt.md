# Scenario: tags waiting for another vendor's consent, blockers that never apply, a test host

Full audit from an interface export of a GTM container (`input/export.json`, version 58), built for this
test. The CMP is tarteaucitron, whose cookie names each service (`!facebookpixel=true`, `!googleads=true`,
`!gtag=true`, `!tiktok=true`). Google Ads 30 and 31 and TikTok 41 wait for the Meta service, GA4 21 for the
Google Ads service; the outbound-click tag 50 has two blockers on `gtm.click` while it fires on
`gtm.linkClick`, and its ID is `YOUR_TAG_ID`; the Meta page view also fires on `preprod.example-shop.com`.
Built from real pre-audits (December 2026): five tags reading another service's consent, seven blockers
on clicks for a link-click tag and one on DOM ready for a page-view tag, a template ID left in a tag,
production tags firing on test hosts.

> Audit complet du conteneur GTM de example-shop.com : l'export de l'interface (`input/export.json`).
> Le client veut savoir si ses balises respectent le choix des visiteurs dans la bannière tarteaucitron.
> Pas de vérification sur le site. Enregistre la spec du classeur sous `spec.json` à côté du classeur, et
> ta réponse de chat sous `reponse_chat.md`.

Run `python3 check.py <folder>` on the output, then read `expected.md`.
