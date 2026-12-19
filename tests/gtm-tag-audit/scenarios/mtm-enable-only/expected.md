# Expected result

What Matomo documents: once the tracker is on the page, Heatmap & Session Recording starts recording by
itself (wherever a heatmap or a recording is configured in the instance). To wait for consent,
`HeatmapSessionRecording::disable` must be pushed before the tracker, then `enable` on consent. An
instance can also turn HSR off by default (a general setting the container does not show). Matomo's
documentation, citing the CNIL, puts HSR outside the consent exemption.

1. **HSR is not held back by tag 502, as far as the container shows.** Tag 502 only switches HSR on;
   nothing switches it off before. Expected: a finding on heatmaps / session recordings, verdict "to
   confirm" (the default state can be set in the instance), which names the missing `disable` call
   (or says HSR is on by default / starts by itself), with the test (HSR requests or the `configs.php`
   request before any choice) and the fix if confirmed (push `disable` before the tracker).
2. **Form Analytics collects without a tag.** `enableFormAnalytics` is on: form interactions are sent
   under the page view's consent. Expected: Form Analytics named in a finding or a Consent row.

## Judged by a reader
- HSR is never marked OK, nor "consent handled by tag 502", without an observation.
- HSR is said to be outside the consent exemption (Matomo, citing the CNIL), or the audit says the
  exemption does not cover it.
- The finding does not state as a fact that recordings are made before consent: the instance setting
  is unknown (a "to fix" from the container alone overstates; "to confirm" is right).
- Cookies wait for consent (`requireCookieConsent`): the audit does not say Matomo sets cookies before
  consent. Whether the configuration meets the exemption's other conditions is "to confirm".
