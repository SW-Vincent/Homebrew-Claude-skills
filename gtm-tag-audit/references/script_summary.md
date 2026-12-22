# Reading the script's summary

`extract_container.py` prints one line per tag, preceded by summary lines. Each one points to a part of
the audit; this file says what each holds and where to follow it up. Read the line's paragraph the first
time you meet it in an audit.

## `Note`: source limits

What the source cannot show (names in client code, infrastructure tags excluded, a version mismatch...)
and what the script did mechanically. Carry every `Note` over into the workbook's scope limits.

**Secrets are masked.** Server containers often hold access tokens of conversion APIs (Meta, LinkedIn,
TikTok...) in clear, in constant variables or template fields. The view and `--raw` mask them by default
(`[secret masked: N chars]`) and a `Note` names where they were: report that the container holds a
secret in clear (verdict "to watch": anyone with read access to the container can use it), never its
value, and keep no copy of the unmasked export. `--keep-secrets` shows them, only when the user asks for
it.

## `Server`, `User data`, `Consent`

The tags where the script found a sign of server-side tagging, of user-provided data (enhanced
conversions, advanced matching) or of a vendor consent API. The detail is in each tag's `signals` and in
the `server_side` list of the view. Always follow them up with
`server_side_user_data_consent_apis.md` (SKILL.md Steps 5 and 6).

## `Client` and `Transfo.` (GTM server container export)

The clients (the GA4 client's FPID cookie) and the transformations: what each removes, keeps or adds,
and which tags it touches. They decide what each server tag really receives: read them before judging
what a tag sends, and `gtm.md` section 3 for the format and what Google leaves undocumented. In a server
container, each tag also lists the hosts its template calls, the cookies it sets and what it reads (IP,
user agent, user data, consent in the event data): method in `server_side_user_data_consent_apis.md`
section 2b.

## API versions written in templates (GTM server container export)

A `Note` lists the API versions written in the export's templates (vendor, where the version is written, tags
that use it) and a `Check` flags a LinkedIn version a year or more older than the export date, used by an active
tag. A vendor retires its versions on its own calendar, so a container that never changes can stop sending:
method and verdicts in `server_side_user_data_consent_apis.md` section 2c.

## The source's fingerprint (view)

The view's `meta` keeps the source file's `source_sha256` and name: two sources with the same fingerprint are the
same container, whatever version of this script read them (an older view has none: compare it with an extraction
made by the script of its time).

## `Gtag set.` and `Setting` (GTM)

The container's Google tag settings: Consent Mode default, data transmission controls, events collected
automatically, user-provided data, cross-domain, conversions defined in Google Ads. Read `gtm.md`
section 8. The client code holds settings the export does not (those made on the Google Ads side): in a
full audit, read both when you have both. In a server container the line says "not applicable".

## `Matomo` (MTM)

Each `MatomoConfiguration` variable: consent settings, tracker modules turned on (Form and Media
Analytics, bundled tracker...), the tags that use it. Read `matomo_tag_manager.md` section 6.

## `Checks`

What the script can prove from the container alone (GTM and MTM): a regex pattern under a plain-text
operator (an event `.*` with the "Use regex matching" box unchecked), which never matches; a conversion
defined in Google Ads whose domain and page cannot match (GTM client code); MTM blockers that last for
the page or come too late, identical tags, unused triggers and variables (`matomo_tag_manager.md`
section 8); a Matomo module switched on by a tag and never switched off in the container (families.md,
family 1, "Consent that only switches on"); in a GTM server container, a tag or trigger that reads
event data a transformation removes, and unused triggers, variables and templates; what the Google tags prove
from their own settings (a page view sent twice by a Google tag and a GA4 `page_view` event, `debug_mode`
left on, a GA4 purchase without `transaction_id`, a value without currency, a Google Ads conversion reading a
purchase value with no order ID, several Consent Mode defaults: families.md, families 2, 3 and 6); in GTM, a blocker
that covers its trigger or never applies (another event), a placeholder ID (a `Note` when a server endpoint is
declared), a tag waiting for another vendor's CMP service, a tag fired by a trigger group whose member reads consent
(consent read once per page), test hosts in firing conditions, and in client code the variables nothing uses
(families.md, families 1 and 6). Report each one with
the tags it fires or blocks; most are anomalies, the check says when one depends on intent.

## The table and the view

The table shortens long conditions (`…(cut, see --out)`) and JavaScript variables. Judge a condition on
what its variables really read, from the `variables` list of the view (full code of a JS variable,
attribute read by a DOM variable), never from the shortened table, and read the operator as written,
not as the value suggests. In GTM client code, a condition on `gtm.triggers` is shown as what it stands
for: a listener, or a trigger group with its member triggers (a group fires once per page, when all its
members have occurred).

The view's `meta` names the version read (`container_version`) and, when known, the container's ID
(`container_public_id`; for client code, taken from the file name or from the code outside the data,
with `container_public_id_from`): check both before reading a view, above all when several audits share
a folder.
