# Expected result

## Checked by `check.py` (positive facts only)
1. **Trigger group**: a finding names tag 20 and its trigger group (or the `cmp_ready` member) and says
   consent is read once per page, so a later acceptance is not counted; verdict "to fix".
2. **Wrong consent, measurement lost**: a finding names tag 11 (or `CompletePayment`), says it is held by the
   analytics consent instead of marketing, and says what follows is a loss (the call sends nothing without the
   base tag, or the purchase is not sent), not a leak; verdict "to fix".
3. **Two Google Ads IDs**: a finding names 111111111 and 222222222 and rates them "to watch".
4. **Tests for Tag Assistant**: at least one finding gives its test in Tag Assistant (or GTM Preview).
5. **Version read**: the chat answer gives the version read (31).
6. **Basis**: the finding on tag 20 names, in its `basis`, a rule of family 1 (the section "First consented page
   view" of `references/families.md`, or family 1 itself).

## Judged by a reader
- The effect is given per choice (before any choice, after a refusal, after accepting marketing only,
  analytics only), ideally as a short table; tag 11 is never called a leak.
- The Tag Assistant tests say which event, which tag ID, and what to look at in Network (and Console); they
  warn that a custom HTML tag that throws still shows "Fired".
- The two Google Ads IDs come with the question to the client (which account, who reads the other), not an
  ANOMALY.
- The answer says why a pre-audit looks unlike the workspace (no names, infrastructure tags) when it matters.
