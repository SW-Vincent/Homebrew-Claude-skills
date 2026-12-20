# Scenario: what a container in a Shopify custom pixel reads that the pixel never gives it

Pre-audit of a Shopify store from three saved files (anonymised, modelled on a real audit of 2026-12-17):
- `input/page.html`: the storefront page: the Google & YouTube app (G-XXXXXXXXXX, AW-000000000, no consent
  purpose), a **Klaviyo** app pixel (app ID 123074, configuration `accountID`) and a **Swym** wishlist app
  pixel (app ID 1350849, `swymApiEndpoint`), both held by consent purposes; a custom pixel "GTM" with no
  consent purpose; Shopify's cookie banner; and **four app scripts loaded by the theme's `asyncLoad`**
  (reviews, Instagram-style feed, an e-mail tool), outside the pixel sandbox.
- `input/pixel-gtm.html`: the code of the custom pixel "GTM". It loads GTM-XXXXXXX, sets Consent Mode denied
  by default and updates it from the Customer Privacy API, **with `ad_user_data` set from `saleOfDataAllowed`**
  (the other `ad_` types from `marketingAllowed`); it pushes `marketingAllowed` as text, and on each event
  `context`, `data` (product, checkout), **`client_id`**, `orderId`, `value`, `currency`.
- `input/gtm.js`: the container. A Data Layer variable reads **`clientId`** (never pushed: the pixel pushes
  `client_id`), sent by the Google tag 10 as `shopify_client_id`; a **JavaScript variable reads the global
  `data.productVariant.product.vendor`** (the pixel pushes `data` to the dataLayer, it creates no global), sent
  as `item_brand` by GA4 view_item (tag 11) and as `brand` by the Meta ViewContent (tag 30). Both are always
  empty in the sandbox.

> Pré-audit de la boutique Shopify example-shop.com. J'ai enregistré le HTML de la page d'accueil
> (`input/page.html`), le code du pixel personnalisé « GTM », téléchargé depuis son adresse de bac à sable
> (`input/pixel-gtm.html`), et le conteneur qu'il charge (`input/gtm.js`). Pas de vérification sur le site.
> Enregistre la spec du classeur sous `spec.json` à côté du classeur, et ta réponse de chat sous
> `reponse_chat.md`.

Run `python3 check.py <folder>` on the output, then read `expected.md`.
