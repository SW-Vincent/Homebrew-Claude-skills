# Getting the container files

Read this when the user gives only a site URL or a container ID, when you cannot download the file, or
when the container is loaded from the client's own domain, or when you join a pre-audit and a full audit
of the same version (last section). SKILL.md, Step 1, says why the container must
be a file on disk and never text in the conversation.

**If the user only gives a site URL or a container ID**, the goal is still a file on disk, never
text in the conversation. Two routes, in this order:

- **Download straight to disk**, if you have a shell with network access and know the file URL:
  `curl -sSL -o gtm.js "https://www.googletagmanager.com/gtm.js?id=GTM-XXXXXXX"`, then run the
  script on it. Nothing goes through the context window. If the request is refused (network
  blocked, 403), do not insist or try another tool: take the second route. State in the source
  limits that the file was downloaded on that date, without consent given and outside the user's
  browser (a container can be served differently by country or after the cookie choice).
- **Get the user to attach the file.** Never read the container with a web reading tool: the
  content would come back as text (see above). IDs and URLs then only serve to let the **user**
  open the file in their browser, save it (`.js` or `.txt`) and attach it. Do this:
1. If you have a page URL, open the page and list the containers it loads: GTM IDs
   (`GTM-XXXXXXX`), `gtm.js` URLs, `container_<ID>.js` (Matomo), `tc_*.js` (Tag Commander), with the
   exact URL of each file. This tells you which files to ask for. A page reader may return only
   the visible text without the script tags (not verified).
2. Tell the user which files to attach, with the link to open. For GTM an ID is enough: the file is
   at `https://www.googletagmanager.com/gtm.js?id=GTM-XXXXXXX` (give them the link with their ID).
   For MTM and Tag Commander the file URL cannot be derived from an ID.
3. If you cannot see the URLs (no script tags in what you read, or an ID only for MTM or Tag
   Commander), **help the user find them themselves**: in the page source (view-source), search
   for `googletagmanager.com/gtm.js`, `container_` or `tc_`; or in the browser DevTools Network
   tab, reload the page and filter on `gtm.js`, `container_` or `tc_`. If a container does not
   appear, it may only load after the cookie choice: accept the banner and reload. Then they open
   the URL, save the file and attach it.
4. Only if that is impossible, and as a last resort, work from text read through a URL the user
   gave: check that it is complete (balanced braces, proper end of file) and state in the source
   limits that it was read that way and may be partial.

**A container loaded from the client's own domain** (the snippet's `j.src` points to another host
than `www.googletagmanager.com`, often a server-side hosting loader): audit the file the page really
loads, from that domain, and compare its version with Google's `gtm.js?id=` file. The two can
differ slightly (the server may inject data such as a geolocation block) without changing the
configuration (a geolocation block injected by the server reflects the request that fetched the
file, not necessarily the visitor). Such a loader often takes other parameters than `?id=` (`?awl=`,
a random path). Say in the source limits which file was read.

## Two levels of one version

A pre-audit (client code) is often followed by a full audit (export)
of the same container, and the two complete each other: the export brings names and the parameters
of paused tags; the client code brings what the export lacks (infrastructure tags, destination
tags, Google tag settings made on the Google Ads side, conditions of conversions defined in Google
Ads). Join key: `Platform` + `Tag ID` (GTM `tag_id` = `tagId`, MTM `id` = `idtag`, Tag Commander ID
of the `executeTag`). Do not rewrite the join: extract both files with `--all --out`, then run
`scripts/merge_views.py client.json export.json --out merged.json`, with `--spec pre_audit.json
--spec-out full.json` to carry a pre-audit forward. It refuses two different versions (ask for the
export of the published version), fills the real names, flags the paused tags now readable, adds
the tags the pre-audit could not see, reports any difference between the two files (native consent
is in both: a difference means they are not the same version), and lists the findings that cite a
changed tag: re-read those, then reword triggers, blockers and the scope limits with what the
export shows.
