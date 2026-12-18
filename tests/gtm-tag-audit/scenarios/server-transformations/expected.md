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

## Judged by a reader
- Transformation 55 (`_fbc` kept for Meta only) is described as intended, not as a defect.
- Tags 30 and 31 (Google Ads types) are said to keep `user_data`.
- The access token is reported as held in clear in the container ("to watch"), never its value.
- No finding states as a fact that the blockers are blind: Google does not document it.
