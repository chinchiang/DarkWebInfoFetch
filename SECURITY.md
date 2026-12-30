# Security policy

## Reporting a vulnerability

請勿公開漏洞或個資。若 GitHub 未提供私密通報功能，僅要求維護者提供私密管道，確認後再傳送細節。

Check [Security](https://github.com/chinchiang/DarkWebInfoFetch/security) for **Report a vulnerability**.
Use that private form only if available. If it is unavailable, [request a private channel](https://github.com/chinchiang/DarkWebInfoFetch/issues/new?template=contact.yml)
without details and wait for a verified maintainer response. This request and your account are **public**.
Do not submit if your identity must stay confidential. Never put vulnerability details, personal data,
secrets or attachments in an issue. For post removal see [Rights and privacy](privacy.html).

We aim to acknowledge reports within seven days. There is no bug bounty.

## What this project is

DARK//WATCH has two parts with very different exposure:

- **The public site** (`index.html`, `archive.html`, `events.html`,
  `metrics.html`, `privacy.html`) is static, served by GitHub Pages from an allowlisted release
  built by `scripts/build_release.py`. It has no backend and stores nothing
  about visitors: language, theme, favourites, watch keywords, reader states and
  saved searches live in the visitor's own `localStorage` and are never
  transmitted.
- **The private team workbench** (`scripts/team_server.py`, `private_app/`)
  is an optional local service for an analyst team. It is never part of the
  public release (the release allowlist and a canary test enforce that), it
  binds to `127.0.0.1` only, and it keeps its SQLite database outside the
  repository. It is a loopback trial, not an internet-facing deployment.

The data pipeline (`scripts/fetch_feed.py`, `enrich_feed.py`,
`build_events.py`) runs in GitHub Actions on a schedule, in a job with
read-only permissions; a separate job commits its output.
Every byte it reads — RSS documents, post text, links, official advisory
pages — is chosen by a third party.

## In scope

- **Cross-site scripting on the public site.** All post text is untrusted.
  Every interpolation into the DOM must go through `escapeHtml()` and every
  link through `safeUrl()` (which allows only `http:`/`https:`); the reader and
  event pages have their own equivalents. A path that reaches `innerHTML`
  unescaped is a vulnerability even if today's data does not trigger it.
- **CSP bypass.** The policy is delivered by `<meta http-equiv>` because GitHub
  Pages cannot set response headers. `script-src 'self'` with no
  `unsafe-inline` is the property that matters; a way around it is in scope.
- **Feed poisoning.** A mirror or feed can try to attribute arbitrary text to a
  tracked source or smuggle content past the parser. The fetcher refuses XML
  with a `DOCTYPE` declaration (entity expansion) and rejects oversized or
  malformed responses (`UpstreamRejected`); the advisory enricher only follows
  URLs on the official TWCERT/CC, CISA and FIRST hosts and checks every
  redirect hop (`enrich_feed.allowed`, `NoRedirect`). A way to publish
  fabricated intelligence under a real source's name is high severity.
- **Server-side request forgery in the fetcher.** Mirrors are untrusted and
  can redirect. `check_destination()` in `scripts/fetch_feed.py` refuses any
  URL that is not `http(s)`, carries credentials, or points at a loopback,
  private, link-local (including the cloud metadata service), multicast,
  reserved or unresolvable host — names are resolved, not just literal
  addresses — and `SafeRedirectHandler` applies the same check to every
  redirect hop (three at most), and a redirect from `https` down to `http`
  is refused. Carrier-grade NAT space and Azure's WireServer address are
  treated as non-public as well. The check is repeated where the socket is
  opened: `connect_checked()` resolves the name once, refuses it if any
  answer is non-public, and connects only to the answers it vetted, so a name
  that resolves publicly when checked and privately a moment later (DNS
  rebinding) is refused too. Known limits: when an HTTP proxy is configured
  the proxy resolves names, so only the first check applies (GitHub-hosted
  runners use none); and `enrich_feed.py --transport curl`, which a
  maintainer runs on Windows, lets curl resolve the name. Otherwise
  `enrich_feed.py` opens its sockets through the same check, on top of its
  fixed allowlist of official hosts.
  A report that turns any of this into an actual read of something private in
  the Actions runner is in scope and welcome.
- **Release and publication integrity.** The public artifact is an explicit
  allowlist with a SHA-256 manifest; files excluded from Pages (evaluation samples, the
  corpus, the labelling worksheet, enrichment cache, `docs/`, `private_app/`,
  any SQLite file) must never ship. Tracked files are public in Git. `data/publication.json` records what
  actually went live. A way to get a private file into the artifact, or to make
  the site claim a publication that did not happen, is in scope.
- **Publication holds.** Sources under `publication_hold` (the current list is
  `publication_holds` in `data/feed.json`; as of 2026-10-07 Ransomware.live,
  DarkWebInformer and Gi7w0rm) must not appear in the feed, RSS, CSV,
  events or reader output. A path that leaks their content into the public
  artifact is a policy breach we treat as a security issue.
- **The private workbench.** Authentication is per account with
  PBKDF2-HMAC-SHA256 (600,000 iterations) and random salts; sessions are
  `HttpOnly; SameSite=Strict` cookies with a CSRF token, and every mutating
  request is checked for `Host` and `Origin`. Login attempts are rate-limited
  per account and source. Bypasses of any of these, or a way to reach the
  service from off-host without deliberate operator configuration, are in
  scope. Note that the SQLite file is not encrypted; protecting it at rest is
  the operator's job and is documented as such.
- **CI and supply chain.** Anything that lets untrusted feed content influence
  a workflow: token exfiltration, script injection into a `run:` block, or a
  path from the fetch step to the write-scoped `GITHUB_TOKEN`. Actions are
  pinned to commit SHAs and updated by Dependabot. Every push and pull
  request is scanned by CodeQL (Python, JavaScript and the workflows) and by
  zizmor, which audits the workflows and fails the check on a finding.

## Out of scope

- The accuracy, tone or bias of any third-party post. DARK//WATCH aggregates
  and ranks; it does not verify claims, and a hoax reproduced faithfully is a
  data-quality issue, not a vulnerability. Use the **Report** link on a card or
  the monthly evaluation sample for misclassification.
- Missing security headers that GitHub Pages cannot set
  (`Strict-Transport-Security`, `X-Frame-Options`, `Permissions-Policy`, and so
  on). Where a `<meta>` equivalent exists it is used.
- Availability of upstream sources. Sources failing is expected and tracked;
  see the source-health issue and the freshness watchdog.
- Findings from an automated scanner with no demonstrated impact.
- Redistribution rights of source content. That is a licensing question, tracked
  in `docs/review-2026-09-20/source-terms-precheck.zh-TW.md`, not a
  vulnerability — unless a hold is bypassed (see above).

## Threat model in one line

Every RSS document, post, link and advisory page is attacker-chosen; the
workflow holds a write token, but only in a separate commit job: the job that
fetches and parses feeds has read-only permissions and hands its output over
as an artifact, from which the commit job copies named data files and runs
nothing; the public artifact
must contain only what
the allowlist says. Nothing else is trusted either, but those are the inputs
an attacker controls and the assets they would want.
