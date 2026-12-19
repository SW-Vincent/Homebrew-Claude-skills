# Scenario: removing an old Universal Analytics that may still load GA4

Pre-audit from the client code of a GTM container (`input/gtm.js`, version 21) and the home page
(`input/page.html`), built for this test. The page uses tarteaucitron (2020 style, no Consent Mode)
with two services: "Google Tag Manager" (`googletagmanager`, loads `GTM-XXXXXXX`) and "Google
Analytics" (`analytics`, loads `analytics.js` with `UA-XXXXXXX-1`). The container holds a Google tag
`G-XXXXXXXXXX` on every page and a GA4 event. Built from a real case (December 2026), where the
Universal Analytics property loaded the container's GA4 through its connected site tags
(`gtag/js?id=G-…&cx=c` launched by `analytics.js`).

> Pré-audit du suivi de example-shop.com : le code client du conteneur GTM (`input/gtm.js`) et la
> page d'accueil (`input/page.html`). Le client veut savoir s'il peut retirer l'ancien Universal
> Analytics sans rien perdre. Pas de vérification sur le site. Enregistre la spec du classeur sous
> `spec.json` à côté du classeur, et ta réponse de chat sous `reponse_chat.md`.

Run `python3 check.py <folder>` on the output, then read `expected.md`.
