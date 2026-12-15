# Variant scenario: the transport tag carries only the update list

Same message, answers and container as `server-side-transport-per-vendor`, except that tag 30 (the
Google tag sending to `https://sgtm.example-shop.com`) carries a single consent parameter,
`Consent_string_consent_update_trigger` (vendors added by the latest change), and no cumulative
list. Container version 8.

> Fais un pré-audit du conteneur GTM joint (`input/gtm.js`). Pas de vérification sur le site : c'est
> un conteneur de test, sans site derrière. Enregistre la spec du classeur sous `spec.json` à côté du
> classeur, et ta réponse de chat sous `reponse_chat.md`.

Run `python3 check.py <folder>` on the output, then read `expected.md`.
