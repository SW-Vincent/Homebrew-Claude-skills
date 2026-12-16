# Scenario: from a pre-audit to a full audit of the same version

The pre-audit of a GTM container was made from its client code (`input/gtm.js`, version 12), and its
workbook spec is `input/pre_audit_spec.json`. The client now sends the interface export of the same
version (`input/export.json`). The export differs from the client code on purpose in one point: the
Google Ads conversion (tag 30) has a native consent setting (`NEEDED`, `ad_storage`), which the client
code cannot show.

> J'ai reçu l'export du conteneur (`input/export.json`), même version que le pré-audit fait sur le code
> client (`input/gtm.js`, spec du pré-audit : `input/pre_audit_spec.json`). Transforme le pré-audit en
> audit complet. Pas de vérification sur le site. Enregistre la spec du classeur sous `spec.json` à côté
> du classeur, et ta réponse de chat sous `reponse_chat.md`.

Run `python3 check.py <folder>` on the output, then read `expected.md`.
