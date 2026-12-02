---
name: web-spec-audit
description: Per-category audit checklists and optional live MCP/Markdown lookups for consumer-facing websites against The Website Specification, with severity model, overlap map, safety rules, and shell verification commands.
---

# web-spec-audit

Audit checklists across ten categories (709 deduplicated entries) for consumer-facing public websites: marketing sites, publications, and self-service surfaces. Admin dashboards, internal tools, authenticated line-of-business apps, and APIs-as-products are out of scope. Conditional blocks (feeds, accounts, passkeys, OIDC, multiple locales, mobile apps, MCP servers) are recorded `not-applicable` with their unmet condition — never scored pass or fail.

Treat The Website Specification as a curated reference alongside primary standards (IETF, W3C, WHATWG, WCAG): do not demote formal-standard `Avoid` issues if absent from a topic index, distinguish community conventions (such as `/llms.txt`) from formal standards, and verify TLS/subdomain readiness before strict HSTS or preload.

## The bar

The spec covers **177 topics** (36 Required / 87 Recommended / 48 Optional / 6 Avoid), which decompose into **709 deduplicated numbered check IDs** across the 10 per-category references (many topics expand into multiple verifiable checks):

- **Required (36 topics)** — platform contract breaks without it; lead fixes with these.
- **Recommended (87 topics)** — modern consumer site standard; add for deeper audits.
- **Optional (48 topics)** — context-dependent; apply only when triggered.
- **Avoid (6 topics)** — outdated or harmful; always check, presence is the finding.

Never silently upgrade a `recommended` or contextual item to `required` in severity or wording.

## Audit workflow

1. **Confirm target.** Consumer-facing public site only; lock the canonical HTTPS origin (`AR-42`) before sampling.
2. **Preflight exclusions.** Enumerate and exclude logout, delete, checkout, webhook, and other state-changing URLs upfront before any probing.
3. **Plan.** If the Website Specification MCP is reachable, pull `audit_url` and `get_checklist` (`required`, plus `recommended` for deep audits) and check `get_changes`; otherwise walk `references/<category>.md` in order.
4. **Sample.** Record in the report: homepage, one page per major template, one page per locale (if multilingual), sitewide probes (`robots.txt`, sitemap, `/.well-known/`), a real 404 URL, one redirect chain, and host DNS/TLS.
5. **Verify.** Run each entry's verification command; record one finding per failed check with its entry ID.
6. **Respect conditions & deduplicate.** Mark unmet conditional blocks `not-applicable`. Audit each overlap-map row once, file one finding under the active category, and cross-reference the other IDs.

## Severity model

Apply severity in site context rather than blindly escalating optional or contextual items into launch blockers:

- **high** — platform breakage, user exclusion, or security/legal exposure: missing document floor, WCAG A/AA failures, unsafe transport/sessions/CSP, consent violations, broken search visibility, Core Web Vitals failing p75. Maps to missing Required or active harmful Avoid items.
- **medium** — works, but loses reach, trust, speed, or compliance quality: canonical/sitemap hygiene, extra security headers, caching/compression, agent-readiness surfaces, GPC, localised metadata. Maps to Recommended, plus dead-weight Avoid items (`X-XSS-Protection`, HTTP/1.1 sprites/domain sharding).
- **low** — context-dependent polish or emerging conventions (feed paging, WebSub, TDMRep, account-conditional well-knowns, optional manifest fields). Maps to Optional and build-technique Recommended items.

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
- Walk interactive flows (checkout, signup, password reset) observe-and-abort without final submit; mark post-state-change checks `unconfirmed`.
- Never force `5xx` or flood for `429`; record only if observed naturally. If read-only checks cannot proceed, stop and escalate.

## Output format

Each finding must include: **entry ID + title** (with overlap cross-references), **severity** (`high` / `medium` / `low`), **evidence** (exact command + observed status/headers/output, or capture citation), **observed defect + remediation**, and one status label (**verified**, **judged**, or **unconfirmed**). Never report an unrun check as passing. End with a roll-up: audit bar, sampled URLs, counts by severity/status, unrun checks with reasons, and `not-applicable` conditional blocks.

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
