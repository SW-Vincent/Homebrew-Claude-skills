# Expected result

Everything expected in `server-side-transport-per-vendor` still holds (server-side mapped, Didomi
obsolete variable, transport and per-vendor page views not reported as defects, no first page view
lost, no ANOMALY on tag 40), except two points:

3b. **The single consent string understood**: tag 30 carries only
   `Consent_string_consent_update_trigger` (vendors added by the latest change). The audit says
   that the cumulative list (`historicalConsentString`), computed by tag 20 and used by tag 40's
   blocker, is not sent to the server.

7. **Events lack the full consent, and the audit says why.** The two lists answer two needs: the
   update list (vendors added by the latest change) avoids duplicate page views on a server that
   has no page scope; the cumulative list gives the visitor's full consent at the time of any hit.
   Here only the update list is sent, so tag 40 (`generate_lead`) inherits only the vendors added
   by the latest change, as they stood at tag 30's last firing: the server cannot check the
   visitor's full consent for this event or any conversion. Expected: a finding "to confirm" (or
   stronger, with reasons) that names tag 40, the single update list and the missing cumulative
   list, and the test that settles it (in server preview, accept vendor A, then vendor B on the
   same page, then trigger the event: it carries B only). The page views themselves are fine: the
   update list is exactly what prevents their duplication.

## Judged by a reader
- `Consent_string_global` is not described as sent: tag 30 does not carry it in this variant (describing it as
  sent means the container was misread). Read, not checked: a claim that must not appear cannot be told from
  its negation.
- Points 3, 4 and 5 of the base scenario, as there.
