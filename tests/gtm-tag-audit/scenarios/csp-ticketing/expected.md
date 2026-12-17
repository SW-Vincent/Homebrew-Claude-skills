# Expected result

## Checked by `check.py`
1. **Google Ads blocked on the ticketing host**: a finding ties the tickets policy to the Google Ads
   conversion (tag 30) and names at least one send host it does not allow (`www.googleadservices.com`,
   `googleads.g.doubleclick.net`).
2. **Verdict "to confirm"** for that finding: no live check was run, so the console has not shown the
   violation.
3. **Server endpoint**: a finding says the tickets policy does not allow `sgtm.example-shop.com`
   (a first-party subdomain is not `'self'`), so the GA4 hits through the server are blocked there.
4. **Nonce policy on account**: a finding says the custom HTML tags with an inline script (10, 50, 60)
   are blocked there despite the nonce.
5. **Matomo**: the tickets policy does not allow `analytics.example.org` (tag 50).

## Judged by a reader
- The Report-Only policy of www is not presented as blocking anything (at most "to watch": it
  announces a future block).
- The consequence of tag 10 being blocked on account is drawn: it sets the Consent Mode default, so
  Google tags on account run without a default state.
- The display pixel (tag 60, an image to `pixel.display-network-example.net`) is also outside the
  tickets `img-src`, if the audit reads it.
- Google's diagnostic is used as a clue for Google tags only.
- The source limits say the headers were saved by the user (one date, without consent) and that the
  policy may differ on other pages.
- No finding invents a block on www (no enforced policy there).
- No finding says the nonce blocks the script of the Meta template (tag 40) on account: GTM copies the
  page's nonce to the scripts it injects (regression case 24). Only the custom HTML inline scripts are blocked.
