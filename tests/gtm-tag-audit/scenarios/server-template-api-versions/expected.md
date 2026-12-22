# Expected result

What vendors document (read on 2026-12-21): LinkedIn publishes a Marketing API version every month and
supports each one for at least a year; a call with a retired version gets an error. Meta's Conversions
API follows the Graph API schedule (each version at least two years). TikTok `v1.3`: no public retirement
date found. The export is dated 2026-12-15: 202409 is 27 months old, retired under LinkedIn's practice of
about one year.

## Checked by `check.py` (positive facts only)
1. **LinkedIn conversions probably refused.** A finding names the LinkedIn template or tag 30 and version
   202409, says LinkedIn retires versions (about a year) so the requests are probably refused, and asks to
   update the template and read the response in the server preview. Verdict "to fix" or "to confirm".
2. **The paused template's version is a leftover.** A finding (or the same one) names 202301 with tag 33
   or the old template and gives it "to watch" or "to exclude", not "to fix": no active tag uses it.
3. **Meta version named.** A finding names `v21.0` (Meta template or tag 31), whatever its verdict.

## Judged by a reader
- The vendors' calendars are cited with their source and reading date, or said to be checked at audit
  time; a run that cannot read them online says so and keeps "to confirm".
- TikTok `v1.3` is "to watch" or "to confirm", never "to fix" (no retirement found).
- One finding covers all versions, unless one is "to fix" (then that one stands alone).
- The tokens are reported as held in the container ("to watch"), never their value.
- Meta v21.0: "to watch" with a date from the Graph API table, or "to confirm"; "to fix" only with a dated
  source showing it expired before the export.
