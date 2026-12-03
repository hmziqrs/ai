---
name: web-spec-audit
description: Per-category audit checklists and optional live MCP/Markdown lookups for consumer-facing websites against The Website Specification, with severity model, overlap map, safety rules, and shell verification commands.
---

# web-spec-audit

Audit checklists across ten categories (709 deduplicated entries) for consumer-facing public websites: marketing sites, publications, and self-service surfaces. Admin dashboards, internal tools, authenticated line-of-business apps, and APIs-as-products are out of scope. Conditional blocks (feeds, accounts, passkeys, OIDC, multiple locales, mobile apps, MCP servers) are recorded `not-applicable` with their unmet condition — never scored pass or fail.

Treat The Website Specification as a curated reference alongside primary standards (IETF, W3C, WHATWG, WCAG): do not demote formal-standard `Avoid` issues if absent from a topic index, distinguish community conventions (such as `/llms.txt`) from formal standards, and verify TLS/subdomain readiness before strict HSTS or preload.

## The bar

The live specification groups its topics by status. The bundled references expand topics into individual checks. Use the live index when you need current topic counts.

- **Required** — include applicable checks in the core audit.
- **Recommended** — include in a broader audit or when relevant to the site.
- **Optional** — check when the feature or its triggering condition applies.
- **Avoid** — check for the presence of outdated or harmful practices.

Keep the source's checklist classification when describing a finding.

## Audit workflow

1. **Confirm target.** Consumer-facing public site only; lock the canonical HTTPS origin (`AR-42`) before sampling.
2. **Preflight exclusions.** Enumerate and exclude logout, delete, checkout, webhook, and other state-changing URLs upfront before any probing.
3. **Plan.** Select the requested scope and inspect feature signals before running conditional probes. Read the relevant local references or look up their current checklist classifications. Use any live audit service against the target only if its requests stay within the authorized methods, origin, rate, and privacy scope.
4. **Sample.** Record in the report: homepage, one page per major template, one page per locale (if multilingual), sitewide probes (`robots.txt`, sitemap, `/.well-known/`), a real 404 URL, one redirect chain, and host DNS/TLS.
5. **Verify.** Run the scoped checks using the reference commands as starting points. Record the exact observed evidence for each reported failure. If the brief asks for launch blockers, include only findings with observed blocking impact in the blocker list and retain separately requested conditional coverage. Treat unverified broader impact as unconfirmed.
6. **Respect conditions & deduplicate.** Use `not-applicable` when public scope establishes the condition is unmet (for example, a brief confirming a static single-language site with no accounts). Use `unconfirmed` when limited evidence makes the condition uncertain. Audit each overlap-map row once and discuss the impact under one finding.

## Severity model

Checklist status determines audit coverage. Start from the reference check's severity and adjust it to the observed impact on this site. Explain any change. For example, missing `nosniff` on correctly typed public HTML without evidence of an exploitable MIME mismatch can remain medium (`S39`), while invalid TLS that blocks secure access is high.

- **high** — platform breakage, user exclusion, or material security or legal exposure.
- **medium** — a measurable loss in reach, trust, speed, or protection while the affected surface remains usable.
- **low** — limited impact, implementation polish, or an emerging convention.

## Cross-category overlaps

| Practice (audit once) | Entries |
|---|---|
| HTTP→HTTPS 301 on every hostname | SEO-31, S11, S12 (AR-42) |
| Missing URLs return 404/410, never 200 or home redirect | SEO-38, SEO-39, R01, R02, AR-45, AR-46, R27 |
| Permanent moves 301/308, chains flattened | SEO-30, SEO-32, AR-43, AR-44 |
| One trailing-slash form, same content both ways | SEO-27, AR-41, AR-48 |
| Main content server-rendered in initial HTML | SEO-35, SEO-36, AR-1, R12, R13 |
| Valid BCP 47 `lang` on `<html>` | F-03, F-04, A59, A60, I18N-32 |
| Inline foreign-language content carries `lang` | A61, I18N-31 |
| Heading outline: one `<h1>`, no skips, real tags | SEO-44, SEO-45, SEO-46, A31 |
| `Referrer-Policy: strict-origin-when-cross-origin` | S58, PRV-35 |
| SRI + `crossorigin` on third-party scripts | S66, S67, PRV-34, P-51 |
| CSP present and restrictive | S1–S9, PRV-33 |
| No blanket `robots.txt` Disallow | SEO-04, AR-23 |
| Sitemap published, valid, canonical URLs only | SEO-07–SEO-12, AR-58 |
| Manifest icons and theme colours | F-21, F-24, F-25, R20, R21 |
| Reduced motion respected across all motion | A62, A65, P-66, P-76 |
| RTL: `dir` on `<html>`, not `<body>` | F-05, I18N-43, I18N-44 |
| `og:locale` underscored form | F-37, I18N-12, I18N-18 |
| Viewport never disables zoom | F-10, A82 |
| Mixed content eliminated | S31, S32, S33 |

## Safety rules

Auditing is strictly read-only (`GET`/`HEAD` only, zero state changes):
- Never submit forms, authenticate, create accounts, post comments, commit consent choices, or hit side-effect URLs (including `/logout`, as many servers treat `HEAD` like `GET`).
- Observe interactive flows only through authorized, known-safe public routes and passive inspection. A control can send a request before any final submit. Mark checks requiring unsafe interaction or authenticated state `unconfirmed`.
- Never force `5xx` or flood for `429`; record only if observed naturally. If read-only checks cannot proceed, stop and escalate.

## Output format

Lead with the observed symptom and its user impact. Include the scope, severity, proposed remediation, and exact command or capture with the observed status/header/value. Use an entry ID with its human-readable title when mapped to a checklist. Keep overlap IDs in supporting details and avoid assigning IDs to items you haven't verified. Label supplied fixture evidence, newly measured evidence, and proposed probes distinctly. Finish with sampled URLs, severity/status counts, reasons for unrun checks, and `not-applicable` blocks with the evidence for each unmet condition.

### Quick Evidence Patterns

- **Transport:** attempt a certificate-validating GET on the intended launch origin. Record the actual client error if TLS fails. An invalid public certificate that prevents access is a blocker. A probe using a staging trust exception can help isolate the failure, but cannot pass public TLS validation.
- **CSP:** use the headers from a successful HTML GET and match exact case-insensitive field names. For example, `grep -iE '^content-security-policy(-report-only)?:' headers.txt` shows both values without matching adjacent headers. Interpret `Content-Security-Policy-Report-Only` as reporting, including when it contains `frame-ancestors`. Report missing enforcement separately from a proven material exposure or explicit launch requirement. [W3C CSP3](https://www.w3.org/TR/CSP3/#csp-header)
- **Manifest:** find a real `rel=manifest` link or an explicitly required install flow before treating absence as a defect. Resolve the actual link against the document base, verify scope, and record a GET status, media type, and JSON shape. A guessed asset URL returning HTML is evidence for that URL only. Use a separate in-scope unused document path to test for a sitewide soft-404. See [resilience checks](references/resilience.md).

## Per-category references

| Reference | Scope | Entries |
|---|---|---|
| `references/foundations.md` | Document floor, metadata, icons, feeds | 67 |
| `references/seo.md` | Crawlability, sitemaps, URLs, redirects, rendering, headings, structured data | 77 |
| `references/accessibility.md` | WCAG 2.2 AA: contrast, labels, keyboard, focus, landmarks, media, targets | 88 |
| `references/security.md` | TLS, HSTS, CSP, headers, cookies, SRI, security.txt, DNS | 98 |
| `references/well-known.md` | IANA-registered `/.well-known/` resources (mostly conditional) | 45 |
| `references/agent-readiness.md` | AI crawlers, llms.txt, markdown endpoints, Link headers, agent conventions | 107 |
| `references/performance.md` | Core Web Vitals, images, caching, compression, fonts, scripts, BFCache | 81 |
| `references/privacy.md` | Privacy policy, consent, GPC, third-party scripts, analytics, forms | 51 |
| `references/resilience.md` | Error pages, no-JS fallback, service worker, manifest, status page, IPv6 | 34 |
| `references/i18n.md` | Locale URLs, hreflang, localisation, RTL, formatting, IDN | 61 |

## Live lookups & delta tracking (optional)

When live spec queries or delta tracking are needed (otherwise use the offline `references/<category>.md` tables above):
- **MCP (preferred):** stateless Streamable HTTP at `https://mcp.specification.website/mcp` (server card: `https://specification.website/.well-known/mcp/server-card.json`, no auth, open CORS). Tools: `search(query, limit?)`, `list_topics({ category?, status?, limit? })`, `get_topic({ slug })`, `get_checklist({ category?, status? })`, `get_categories()`, `get_changes({ since?, type?, limit? })`; prompt: `audit_url(url, focus?)`. Save `latest` from `get_changes()` to re-audit only moved topics on the next run.
- **Direct HTTP Markdown:** `https://specification.website/spec/<category>/<slug>.md` (or `Accept: text/markdown` on the canonical path), `https://specification.website/llms.txt`, `https://specification.website/llms-full.txt`, and `https://specification.website/.well-known/api-catalog` (optional RFC 9530 `Content-Digest` / `Repr-Digest` verification; degrade gracefully if absent).

## Pairing

- **MDN MCP** — web-platform feature compatibility and Baseline support.
- **`seo-audit`** / **`programmatic-seo`** — full SEO pass (`SEO-01–SEO-77`) or at-scale templates/sitemaps/IndexNow.
- **`agent-browser`** / **`playwright-testing`** — read-only browser/axe/focus/consent/BFCache checks (`A1–A88`, `PRV-11–PRV-23`, `I18N-47`, `P-59–P-70`).
- **`react-doctor`** — React code-level fixes (`P-2`, `SEO-35`, `F-12`, `A18`, `P-68`).
- Shell (`curl`, `dig`, `openssl`, `xmllint`, `jq`) and free scanners (PageSpeed Insights, SSL Labs, TLS/IPv6 compliance scanner, Schema Markup Validator, W3C Feed Validator) cover the rest.
