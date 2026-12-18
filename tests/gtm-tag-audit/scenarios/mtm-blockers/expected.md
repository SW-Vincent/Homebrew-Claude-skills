# Expected result

How the MTM engine behaves (checked in the source of `matomo-org/tag-manager`, `javascripts/tagmanager.js`):
when a blocking trigger is met, `block()` marks the tag as blocked and nothing unblocks it until the page is
reloaded; triggers that block a tag are set up before the others, then by ID, so a blocker on the same event
wins, but a blocker on a later event cannot undo a tag that has already fired.

1. **Tag 402 stays blocked for the rest of the page.** After one click on a `no-track` element, no outbound
   click is measured until the next page load, whatever the link. Expected: a finding "to fix" naming tag 402,
   which says the block lasts for the rest of the page, and recommends a firing condition (exclude `no-track`
   in trigger 303) instead of a blocker.
2. **Tag 403's blocker never prevents it.** The tag fires on the page view; a click always comes after, so the
   blocker cannot stop it on that page (the widget is already loaded). Expected: a finding "to fix" naming
   tag 403, which says the tag has already fired when the blocker is met. If the audit adds that the opt-out
   should be handled by the widget itself or by a consent condition, that is right.
3. **No consent in the configuration.** `requireConsent` and `requireCookieConsent` are false and no tag drives
   consent: "no consent mechanism in the container*", to confirm with a real test (the CMP may hold the
   container), never "Matomo measures without consent" as a fact.

## Judged by a reader
- Tag 404 (click on `#btn-devis`) is counted on a right or middle click too (MTM click triggers listen to
  `contextmenu` and the middle button): mentioned as a point to watch or a note, with the fix (condition on
  `ClickButton` equals `left`) if the audit raises it. Not required.
- The `equals` comparisons (`btn-devis`, `chat-optout`, `contact-form`) ignore case in MTM: no finding claims
  they are case-sensitive.
- Tag 405 (FormSubmit on `#contact-form`) is not called a defect: at most a note that a form sent by script
  without a native submit, or shown in an iframe, is not seen.
- No finding says the blocker of tag 402 "works on the clicked element only".
- The chat widget host (`widget.chat-vendor-example.net`) is reported as a third-party call loaded with no
  consent condition.
