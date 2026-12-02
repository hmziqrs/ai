# Resilience — 34 audit checks

Behaviour under failure: error and maintenance pages with correct statuses, graceful degradation without JavaScript, offline support, PWA manifest, monitoring/status separation, deprecation signalling, Redirect-By, and IPv6.
Checklist (`meta/checklist.md`): **Required** — custom error pages · **Recommended** — maintenance pages and 503, graceful degradation, web app manifest, monitoring and uptime, Redirect-By header, IPv6 reachability.
Severity: **high** = breaks platform contract or harms users · **medium** = real defect degrading site · **low** = polish (full model in `SKILL.md`).

- **R01 — Missing URLs must return HTTP 404, never 200** (high · `error-pages`): `curl -sI $URL/<random-unused-path>` — status is 404 (no redirects followed) with custom error body, not a 200 "not found" page.
- **R02 — Unknown URLs must not redirect to the homepage** (medium · `error-pages`): `curl -s -o /dev/null -w '%{http_code} %{redirect_url}\n' $URL/<random-unused-path>` — expect 404 with empty `redirect_url`, not 3xx to `/`.
- **R03 — The 404 page offers a way forward** (medium · `error-pages`): `curl -s $URL/<random-unused-path> | grep -Ei 'href="(/|$URL/)"|<form'` — HTML contains a homepage link and a search form or popular-section links.
- **R04 — The 404 page keeps site navigation** (low · `error-pages`): `curl -s $URL/<random-unused-path> | grep -Ei '<nav|<header|<footer'` — same chrome as normal pages is present.
- **R05 — The 404 message renders without a heavy JS bundle** (low · `error-pages`): `curl -s $URL/<random-unused-path> | grep -i 'not found\|could not find'` — wording appears in raw HTML without scripting.
- **R06 — Server errors return 500 and leak no implementation details** (high · `error-pages`): On any 5xx observed: `curl -s <erroring-url> | grep -Ei 'traceback|exception|\.php|Warning:|at /'` returns nothing (do not force a 500).
- **R07 — Multilingual sites serve a localized 404** (low · `error-pages`): `curl -s $URL/fr/<random-unused-path> | grep 'lang="fr"'` — localized heading/copy, home link, and search pointed at `/fr/`.
- **R08 — Planned downtime returns 503, never 200** (medium · `maintenance-pages`): During maintenance (or when maintenance page is served): `curl -sI $URL/` returns 503, not 200 (not observable while site is up).
- **R09 — 503 responses carry Retry-After** (medium · `maintenance-pages`): On any 503 response: `curl -sI $URL/ | grep -i '^retry-after:'` — value is seconds or an HTTP-date.
- **R10 — The maintenance page is self-contained** (low · `maintenance-pages`): When maintenance body is served: `curl -s $URL/ | grep -Ei '<(script|link|img)[^>]+(src|href)="https?://'` returns no cross-origin subresources.
- **R11 — Rate limiting uses 429 with Retry-After** (low · `maintenance-pages`): Observable only if throttled: response is 429 with `Retry-After` (do not force throttling).
- **R12 — Core content and navigation work without JavaScript** (high · `graceful-degradation`): `curl -s $URL/ | grep -i '<h1'` — heading and body copy are in server HTML (not empty `<div id="root">`); reload with JS disabled in DevTools to confirm content and primary nav work.
- **R13 — Visible content is not gated behind JavaScript** (medium · `graceful-degradation`): `curl -s $URL/<content-page>` — article/body text is in raw HTML and not hidden by inline `display:none`/`hidden` awaiting script.
- **R14 — Menus, accordions, dialogs operable natively** (low · `graceful-degradation`): With JS disabled, primary menu/accordion opens; HTML uses native controls (`grep -c '<details\|<dialog'`) or plain `<a href>` nav links.
- **R15 — Service worker serves a cached offline fallback page** (low · `offline-support`): Locate worker URL in source, `curl -s $URL/sw.js` contains a `navigate`-mode fetch handler and precached offline URL; DevTools Offline + reload renders fallback (Lighthouse v12+ removed PWA checks).
- **R16 — Cache names are versioned and old caches cleaned** (low · `offline-support`): `curl -s $URL/sw.js | grep -iE "cache|activate"` — versioned cache name (e.g. `v1`) and old-cache deletion on `activate`.
- **R17 — The shipped worker has a kill switch** (low · `offline-support`): `curl -s $URL/sw.js | grep -i 'unregister\|sw=off'` — worker (or registering page) implements an unregister path.
- **R18 — Manifest linked from the HTML head** (medium · `pwa-manifest`): `curl -s $URL/ | grep -i 'rel="manifest"'` — manifest link exists and its `href` fetches with 200.
- **R19 — Manifest carries the installability fields** (low · `pwa-manifest`): `curl -s $URL/manifest.webmanifest | jq` — `name` or `short_name`, `start_url`, and `display` are present and parse.
- **R20 — Icons: 192px, 512px, and a maskable variant** (low · `pwa-manifest`): `curl -s $URL/manifest.webmanifest | jq '.icons'` — check sizes/purpose; `curl -sI` each icon URL returns 200 + `image/png`; visually verify maskable safe zone in a maskable-icon previewer.
- **R21 — theme_color and background_color set** (low · `pwa-manifest`): `curl -s $URL/manifest.webmanifest | jq '.theme_color, .background_color'` — both are non-null colour values.
- **R22 — start_url resolves to a live page** (medium · `pwa-manifest`): Extract `start_url` from manifest, `curl -sI $URL<start_url>` returns 200.
- **R23 — Manifest served with the correct content type** (medium · `pwa-manifest`): `curl -sI $URL/site.webmanifest` — 200 with `content-type: application/manifest+json`.
- **R24 — Status page on a separate host** (low · `monitoring-uptime`): `dig +short status.$HOST` vs `dig +short $HOST` return different addresses; `dig +short NS` shows separate DNS from the main domain.
- **R25 — RUM/error beacons post same-origin** (low · `monitoring-uptime`): In browser Network panel, error/vitals beacons target the site's own origin, not a third-party collector; CSP `connect-src` needs no vendor origin.
- **R26 — Deprecated resources announce Deprecation/Sunset headers** (low · `deprecation-and-sunset`): For each deprecated endpoint: `curl -sI <url> | grep -iE 'deprecation|sunset|link'` — both dates present, ordered correctly, with a `rel` link.
- **R27 — Retired URLs return 410 or 404, not 200** (low · `deprecation-and-sunset`): `curl -sI <retired-url>` — status is 410 or 404, never 200.
- **R28 — Deprecation value is a date, not a boolean** (low · `deprecation-and-sunset`): `curl -sI <deprecated-url> | grep -i '^deprecation:'` — value is `@<unix-seconds>` (RFC 9745 structured-field date), not `true` or an HTTP-date.
- **R29 — Redirects are signed with Redirect-By** (low · `redirect-by`): `curl -sI <url-known-to-redirect> | grep -i 'redirect-by'` — header appears next to `Location`; `curl -sIL` shows every hop signed.
- **R30 — Redirect-By value leaks no infrastructure detail** (low · `redirect-by`): Inspect every `Redirect-By`/`X-Redirect-By` value in the redirect chain — no version strings, `.php`/file paths, or rule IDs.
- **R31 — AAAA records published for apex and www** (medium · `ipv6`): `dig +short AAAA $HOST` and `dig +short AAAA www.$HOST` — both return addresses.
- **R32 — The IPv6 address actually answers** (high · `ipv6`): `curl -6 -sI $URL/` from an IPv6-capable network completes with valid cert and expected status (timeout or TLS error with AAAA fails).
- **R33 — IPv6 and IPv4 serve the same site** (medium · `ipv6`): Compare `curl -6 -sI $URL/` vs `curl -4 -sI $URL/` — same status, redirects, and headers (or verify via an IPv6/DNS compliance scanner).
- **R34 — Authoritative name servers reachable over IPv6** (low · `ipv6`): `dig +short NS $HOST`, then `dig +short AAAA <ns>` for each — at least two return addresses (or verify via an IPv6/DNS compliance scanner).
