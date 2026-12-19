# Expected result

## Checked by `check.py` (positive facts only)
1. **The contact e-mail is a GA4 user property in clear.** A finding names tag 12 (or `contact_email`) and
   says the e-mail is sent as a user property (not through user-provided data), in clear, against Google's
   rules on personal data in GA4. Verdict "to fix".
2. **The quote e-mail, end to end.** A finding follows it from the page (pushed in clear) through tag 11 to
   the server, where transformation 52 (by number or name) removes `user_data` for the vendor tag 32, so the
   vendor probably receives no e-mail while Google Ads keeps it.
3. **Read, not observed.** The workbook says that the steps were read and none observed, or that what the
   server sends to the vendors is server to server, invisible from the browser (a finding, a limit or the
   Server-side sheet).

## Judged by a reader
- Each step of the quote e-mail says whether it was read (page code, containers) or observed; nothing is
  called observed, since no live check or preview was run.
- The page pushing the e-mail in clear is not a defect in itself (Google's tags hash user-provided data);
  the defect is the user property, and the mismatch between tag 32 and transformation 52.
- No consent mechanism in the web container is reported (family 1), as a separate finding.
