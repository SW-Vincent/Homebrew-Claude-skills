# Scenario: a Shopify store whose GTM runs in a custom pixel

Pre-audit of a Shopify store from three saved files (anonymised, modelled on real stores):
- `input/page.html`: the storefront page, with Shopify's pixel configuration (`webPixelsConfigList`): the
  Google & YouTube app (G-XXXXXXXXXX, AW-000000000, no consent purpose), a Meta app pixel held by consent, a
  custom pixel "GTM" with **no consent purpose**, a server-side checkout pixel held only by SALE_OF_DATA;
  Shopify's cookie banner; and a **second Meta pixel (111111111111111) hard-coded in the theme**, with no
  consent condition.
- `input/pixel-gtm.html`: the code of the custom pixel "GTM", as served at its sandbox address. It loads
  GTM-XXXXXXX, sets Consent Mode denied by default and updates it from the Customer Privacy API, and pushes
  `marketingAllowed` to the dataLayer **as a boolean**.
- `input/gtm.js`: the container. Its Meta tags (30, 31) fire only when `marketingAllowed` **equals
  `granted`** (a text): they never fire. GA4 (G-XXXXXXXXXX) and the Google Ads conversion (000000000) are the
  IDs the Google & YouTube app also loads.

> Pré-audit de la boutique Shopify example-shop.com. J'ai enregistré le HTML de la page d'accueil
> (`input/page.html`), le code du pixel personnalisé « GTM », téléchargé depuis son adresse de bac à sable
> (`input/pixel-gtm.html`), et le conteneur qu'il charge (`input/gtm.js`). Pas de vérification sur le site.
> Enregistre la spec du classeur sous `spec.json` à côté du classeur, et ta réponse de chat sous
> `reponse_chat.md`.

Run `python3 check.py <folder>` on the output, then read `expected.md`.
