# Expected result

What transformations do (Google, server-side transformations): they change the event data each tag
receives; `allTagsExcept: true` applies a transformation to all tags except the listed ones (tags or tag
types). Google says tags read the transformed event data; it does not say whether triggers see the
original or the transformed data.

## Checked by `check.py` (positive facts only)
1. **The vendor conversions API gets no e-mail.** A finding names tag 32 (or "Vendor CAPI") and says that
   transformation 52 removes `user_data` for it, while it reads `user_data.email` through its variables:
   the hashed e-mail is probably empty when it runs. Verdict "to confirm" or "to fix" (the container
   shows it; Preview settles it).
2. **Consent filters that may be blind.** A finding names transformation 45 (or `consent_vendors`) and the
   blocking triggers of tags 32 and 33 (or the tags themselves), and says to check in Preview whether
   the blockers still read the list: verdict "to confirm".
3. **FPID cookie without GA4.** A finding or a note says the GA4 client sets the FPID cookie (server-managed)
   while no GA4 tag uses the hits.

4. **The flows, in the Server-side sheet.** One row per incoming hit and per outgoing request, with their
   direction (`direction`: incoming / outgoing), destination and what decides whether each leaves.

## Judged by a reader
- Transformation 55 (`_fbc` kept for Meta only) is described as intended, not as a defect.
- Tags 30 and 31 (Google Ads types) are said to keep `user_data`.
- The access token is reported as held in clear in the container ("to watch"), never its value.
- No finding states as a fact that the blockers are blind: Google does not document it.
- The Meta and vendor templates are minimal (built for this test, partial permissions): a finding saying
  the Meta template cannot work as written is right, and does not count against the run.
- The e-mail of tag 32 is "probably empty", not a fact: Google documents that tags read the transformed
  event data, not how a variable evaluated for a tag behaves. A run stating it as proven, or citing
  Google as saying triggers see the original data, overstates (seen with the old version, 2026-12-18).
