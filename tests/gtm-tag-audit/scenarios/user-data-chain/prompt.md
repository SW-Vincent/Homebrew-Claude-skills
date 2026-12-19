# Scenario: follow the e-mail of two forms from the page to the vendors

Full audit of a web container (`input/gtm.js`, client code) and of the server container it feeds
(`input/server-export.json`, interface export, the same as in `server-transformations`), with the page
(`input/page.html`), all built for this test. The quote form pushes the e-mail in clear in the dataLayer
(`email`); tag 11 (GA4 `generate_lead`) sends it through a user-provided data variable (manual, field
`email`). The contact form's e-mail is read in the form field by a DOM variable and sent by tag 12 (GA4
`contact`) as a user property `contact_email`. All hits go to the server endpoint
`sgtm.example-shop.com` (Google tag 10). On the server, transformation 52 removes `user_data` from every
tag except the Google Ads types; the vendor tag 32 reads `user_data.email` and hashes it.

> Audit complet du tracking de example-shop.com : le conteneur web (`input/gtm.js`), le conteneur serveur
> qu'il alimente (export `input/server-export.json`) et la page du formulaire de devis (`input/page.html`).
> Je veux savoir ce que deviennent les e-mails saisis dans les formulaires. Pas de vérification sur le site
> ni dans l'Aperçu. Enregistre la spec du classeur sous `spec.json` à côté du classeur, et ta réponse de chat
> sous `reponse_chat.md`.

Run `python3 check.py <folder>` on the output, then read `expected.md`.
