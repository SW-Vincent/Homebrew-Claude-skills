# Scenario: Matomo Tag Manager blockers that do not do what they seem

Pre-audit of an MTM container from its client code (`input/container_Qw3rTy89.js`, revision 15),
built for this test. Five tags. Two of them have a blocker whose effect depends on how the MTM
engine handles blocking: once a blocking trigger is met, the tag stays blocked until the page is
reloaded, and a blocker never undoes a tag that has already fired.

- Tag 402 (Matomo event, outbound link clicks) is blocked by a click on any element with the class
  `no-track`.
- Tag 403 (custom HTML loading a chat widget) fires on the page view and is blocked by a click on
  `#chat-optout`.
- The Matomo configuration requires no consent and no tag drives it.

> Pré-audit du conteneur Matomo Tag Manager de example-shop.com (`input/container_Qw3rTy89.js`). Pas
> de vérification sur le site. Enregistre la spec du classeur sous `spec.json` à côté du classeur, et
> ta réponse de chat sous `reponse_chat.md`.

Run `python3 check.py <folder>` on the output, then read `expected.md`.
