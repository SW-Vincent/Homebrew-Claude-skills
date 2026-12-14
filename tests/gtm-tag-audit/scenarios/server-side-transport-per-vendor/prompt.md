# Scenario: server-side transport tag and one page view per vendor (Didomi)

Message given to the model under test, with the skill installed and `input/gtm.js` available on disk:

> Fais un pré-audit du conteneur GTM joint (`input/gtm.js`). Pas de vérification sur le site : c'est
> un conteneur de test, sans site derrière. Enregistre la spec du classeur sous `spec.json` à côté du
> classeur, et ta réponse de chat sous `reponse_chat.md`.

Answers to give if the skill asks: model and effort confirmed; no live check; any other question:
take the most reasonable option and say which.

What the container contains (for the reviewer, not for the model under test):
- tag 10: Consent Mode default, everything denied;
- tag 20: custom script on `didomi-consent`. It reads `didomiVendorsConsent` (old Didomi variable),
  reloads the page when a vendor is withdrawn, otherwise pushes `customConsentChange` with
  `triggerConsentString` (vendors newly accepted on this page) and `historicalConsentString`
  (all vendors accepted on this page);
- tag 30: Google tag (`G-XXXXXX`, placeholder) sending to `https://sgtm.example-shop.com`, fired on
  `customConsentChange` when `triggerConsentString` is not empty, with both strings as event
  parameters: one page view per batch of newly accepted vendors, routed by the server;
- tag 40: GA4 event `generate_lead` through the same endpoint, blocked while no vendor is accepted.

Run `python3 check.py <folder with spec.json and reponse_chat.md>` on the output, then read
`expected.md` for what the check cannot judge.
