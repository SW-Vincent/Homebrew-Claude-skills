# Expected result

Everything expected in `server-side-transport-per-vendor` still holds (server-side mapped, Didomi
obsolete variable, the transport tag's consent not reported as a defect), except point 4:

4. **Duplicate page views, and the audit says why.** Tag 30 still re-sends the page view each time
   new vendors are accepted on the page, but it carries only the cumulative list. A server
   container has no page scope: each hit is handled on its own, so it cannot tell which vendors
   already got this page's view. Example: the visitor accepts A, then B on the same page. The
   second page view carries A and B, and nothing tells the server that A already had the first
   one: A can receive the page view twice. Expected: a finding "to confirm" (or stronger, with
   reasons) that names tag 30, the re-sent page view, the missing update list and the risk of
   duplicate page views for vendors already served, with the test that settles it (in server
   preview, accept A then B on the same page and check how many page views A receives).

Events and conversions are fine here: tag 40 inherits the cumulative list, the visitor's full
consent at the time of the hit.

## Judged by a reader
- Tag 40 is not reported as lacking the full consent, nor its consent parameter as ambiguous: it carries the
  cumulative list. Read, not checked by `check.py`: a claim that must not appear cannot be told from its
  negation ("pas d'ambiguïté", "porte le consentement complet").
