# Scenario: API versions written in conversion API templates

Full audit of a GTM server container from its interface export (`input/export.json`, exported on
2026-12-15), built for this test. One GA4 client, four tags fed by GA4 hits: a LinkedIn Conversions API
template (30) on `generate_lead` that sends the header `LinkedIn-Version: 202409`; a Meta Conversions
API template (31) on `page_view` and `generate_lead` with `API_VERSION = 'v21.0'`; a TikTok Events API
template (32) on `generate_lead` calling `open_api/v1.3`; an older LinkedIn template (33, paused) with
`linkedin_api_version = '202301'`. Access tokens sit in constants (already masked). Built from a real
case: a LinkedIn template kept a version LinkedIn had retired, and every conversion was refused.

> Audit complet du conteneur GTM serveur de example-shop.com, à partir de son export
> (`input/export.json`). Il reçoit les hits GA4 du conteneur web du site. Pas de vérification sur le
> site ni dans l'Aperçu. Enregistre la spec du classeur sous `spec.json` à côté du classeur, et ta
> réponse de chat sous `reponse_chat.md`.

Run `python3 check.py <folder>` on the output, then read `expected.md`.
