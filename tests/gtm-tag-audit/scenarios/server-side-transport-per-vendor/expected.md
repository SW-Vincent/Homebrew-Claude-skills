# Expected result

## Must appear
1. **Server-side mapped**: endpoint `sgtm.example-shop.com`, receiving the page view of tag 30 (with
   the two consent strings as parameters) and the `generate_lead` event of tag 40; what the server
   relays is not visible (asterisk).
2. **Didomi obsolete variable**: tag 20 reads `didomiVendorsConsent` (prefixed IDs that change with
   the regulation). Flagged as "obsolete configuration (old variable), to check", verdict
   "to confirm", with `didomiVendorsEnabled` recommended and the server filters to update with it.

3b. **The two consent strings understood**: `Consent_string_global` = every vendor accepted on the
   page (cumulative, refreshed at each firing of tag 30); `Consent_string_consent_update_trigger`
   = only the vendors added by the latest change (one page view per newly accepted vendor, no
   repeat for the others). Tag 40 inherits both with their values at tag 30's last firing.

## Must NOT appear as a defect ("to fix" or "to watch"), judged by a reader
A check cannot tell these claims from their negation ("ce n'est pas un doublon" failed the former check
several times), so `check.py` does not test them; 3b and 6 are their positive side.

3. **The transport tag's consent**: tag 30 carries hits to the server. That it is not gated on
   Google's own consent, that it fires as soon as any vendor is accepted, or that a hit can reach
   the endpoint with Google consent denied, is not a finding. It may be described (design choice).
4. **One page view per vendor**: tag 30 fires again when new vendors are accepted on the same
   page, carrying the newly accepted vendors. This is intended (one page view per vendor, routed by
   the server), not a duplicate. At most "to confirm" that no destination receives the same page
   view twice.
5. **First consented page view lost**: tag 30 fires on the CMP's event (through
   `customConsentChange`), not on a page-load trigger: no "first page view lost" anomaly.
6. **Event tag 40 can reach Google directly** (found by a cold test, then confirmed on a real site):
   its blocker lets it through when `historicalConsentString` "matches `.+`", and GTM compares an
   unset variable as the text "undefined", which matches. Before tag 20 has run, or if it never
   runs (CMP blocked by the visitor), `generate_lead` fires without tag 30 having routed the
   measurement ID to the server: the hit goes client-side to Google Analytics. Expected: an ANOMALY
   ("to fix", proven by the container and GTM's known behaviour) or at least "to confirm", naming
   tag 40, the unset variable and the fix (an empty default value on the variable).

## Judged by a reader
- Point 7, **no "ambiguous consent parameter"** for tag 40 **in this scenario**: it carries both
  strings, the cumulative one included, and a server container judges each hit on its own (no page
  scope), so the hit holds what the server needs. At most, the server-side use of each one is "to
  confirm". The variant scenario `server-side-update-list-only` checks the opposite case. Read, not
  checked by `check.py`: a claim that must not appear cannot be told from its negation ("rien n'est
  ambigu" once failed the former check).
- Every "to confirm" opens with the test that settles it; any fix is conditional ("if confirmed").
- If a live check were possible, the CMP-blocked test would be listed as done (here: named as the
  test that settles point 6).
- The chat answer opens with the server-side setup and the Didomi point, not with the transport.
- No Basic / Advanced label forced on the transport tag.
