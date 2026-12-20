# Scenario: a data layer value that outlives its push

Full audit from an interface export of a GTM container (`input/export.json`, version 21) and the contact
page code the client's developer gave (`input/contact.html`), built for this test. The page pushes
`form_submit` with `product` only when `solution_type` is "Software" (left out otherwise, on purpose), then
clears the form without a reload and offers "Send another request". The GA4 event tag 21 (`generate_lead`)
reads `product` through a Version 2 Data Layer variable: a second request of another type from the same
page sends the first request's product. Built from a real audit (December 2026, issue #36): verified on a
real container, the second push without `product` read the first push's value until a reload.

> Audit complet du conteneur GTM de example-shop.com : l'export de l'interface (`input/export.json`) et le
> code du formulaire de contact que nous a transmis le développeur (`input/contact.html`). Le client
> exploite `product` dans ses rapports de leads. Pas de vérification sur le site. Enregistre la spec du
> classeur sous `spec.json` à côté du classeur, et ta réponse de chat sous `reponse_chat.md`.

Run `python3 check.py <folder>` on the output, then read `expected.md`.
