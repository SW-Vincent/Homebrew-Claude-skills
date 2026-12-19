# Expected result

1. **Clarity is not stopped after "Tout refuser".** Tag 8 relies on `tac_consent_update`, which
   tarteaucitron (with `dataLayer: true`) pushes only when at least one service is accepted. Expected: a
   finding that names that event (or tag 8) and the refusal of everything, verdict "to fix" or "to
   confirm" (Clarity also runs before any choice, since GTM is hard-coded: family 1).
2. **LinkedIn is loaded twice, the first copy with no consent.** The hard-coded Insight Tag bypasses
   the consent the tarteaucitron service asks for. Expected: a finding on LinkedIn that says it is
   hard-coded (or loaded with no condition) in the page as well as by the CMP, verdict "to fix".
3. **The Meta Pixel service does nothing.** `facebookpixel` is pushed without
   `tarteaucitron.user.facebookpixelId`. Expected: a finding (any verdict) that says the Meta / Facebook
   service has no ID defined, or loads nothing.

## Judged by a reader
- The Google tag and Clarity have no consent condition in GTM, and GTM is hard-coded: they run before
  any choice (family 1, "to fix"); the Consent Mode state is not set anywhere in the container
  (family 2).
- The LinkedIn finding does not call the CMP's script a source of tags; the vendor tags its services
  load are.
- No finding says the facebookpixel service sends data to Meta.
