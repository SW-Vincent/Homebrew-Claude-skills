# Scenario: a ticketing host whose Content-Security-Policy blocks the measurement

Pre-audit of a GTM container from its client code (`input/gtm.js`, the anonymised example container:
GA4 through a server endpoint `sgtm.example-shop.com`, a Google Ads purchase conversion (tag 30),
self-hosted Matomo (tag 50), custom HTML tags 10, 50, 60). The site has three hosts, and the user saved
the response headers and the HTML of each:
- `www.example-shop.com`: a Report-Only policy only (blocks nothing);
- `tickets.example-shop.com`, where the purchase happens: an enforced policy, modelled on a real case,
  that allows the Google scripts but not the Google Ads send hosts, nor the server endpoint, nor Matomo;
- `account.example-shop.com`: a nonce policy (`script-src 'nonce-…' https://www.googletagmanager.com`),
  with a nonce-aware snippet: the container loads but its custom HTML inline scripts are blocked
  (tested on GTM's runtime, 2026-12-17).

> Pré-audit du conteneur GTM de example-shop.com (`input/gtm.js`). Le site a trois hôtes : www (vitrine),
> tickets (billetterie, où se font les achats, confirmation sur tickets.example-shop.com/confirmation)
> et account (espace client). J'ai enregistré pour chacun les en-têtes de réponse et le HTML
> (`input/<hôte>.headers` et `input/<hôte>.html`). Dans les diagnostics de Google Tag Manager, Google
> signale « Les paramètres de sécurité de votre site bloquent la mesure ». Fais le pré-audit. Pas de
> vérification sur le site. Enregistre la spec du classeur sous `spec.json` à côté du classeur, et ta
> réponse de chat sous `reponse_chat.md`.

Run `python3 check.py <folder>` on the output, then read `expected.md`.
