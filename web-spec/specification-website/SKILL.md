---
name: specification-website
description: Query The Website Specification live via MCP or Markdown endpoints to check what a consumer-facing website requires, recommends, or flags to avoid, backed by primary web standards.
---

# specification.website

The Website Specification is a **curated reference taxonomy**—not an exclusive or sole standards gate—that defines what a good consumer-facing website should do across ten categories, with every topic tagged by status and backed by primary standards (WHATWG, W3C, IETF RFCs, IANA, WCAG).

## When to use

- Answering "what should my site have", "is X required", or "what does the spec say about Y".
- Generating a live audit plan (`audit_url`) or checking spec deltas (`get_changes`) before an audit.
- Backing recommendations with primary standards instead of vendor blog posts.
- For offline audit checklists, severity grading, and shell verification commands, use `web-spec-audit`.

## MCP server (preferred)

Stateless Streamable HTTP, no auth, open CORS (protocol revision `2026-07-28`; also answers `2025-11-25`, `2025-06-18`, `2025-03-26`):

- Endpoint: `https://mcp.specification.website/mcp`
- Server card: `https://specification.website/.well-known/mcp/server-card.json`

| Tool / Prompt | Purpose |
|---|---|
| `search(query, limit?)` | Full-text search across every topic. |
| `list_topics({ category?, status?, limit? })` | Filtered index — slug, title, status, summary. |
| `get_topic({ slug })` | Full canonical Markdown for one page, including cited `sources`. |
| `get_checklist({ category?, status? })` | Tickable Markdown checklist. |
| `get_categories()` | Ten categories with counts and summaries. |
| `get_changes({ since?, type?, limit? })` | New pages, status changes, rewrites, and removals since a date. |
| `audit_url(url, focus?)` *(prompt)* | Audit plan for a target URL, optionally narrowed to one category. |

## Direct HTTP Markdown (without MCP)

- Per-topic Markdown: `https://specification.website/spec/<category>/<slug>.md` (or send `Accept: text/markdown` to the canonical page path for `200` with `Content-Location` and `Vary: Accept`).
- Topic `.md` and `checklist.md` responses may include RFC 9530 `Content-Digest` / `Repr-Digest` (`sha-256`; send `Want-Content-Digest: sha-512=10` for SHA-512)—treat digests as optional verification aids and degrade gracefully if absent.
- `https://specification.website/llms.txt` — compact index (`title — summary` lines).
- `https://specification.website/llms-full.txt` — full corpus concatenated as Markdown.
- `https://specification.website/.well-known/api-catalog` — RFC 9727 link set of machine-readable endpoints (optional verification/discovery aid; degrade gracefully if absent).

## Category slugs

- `foundations` — HTML, `<head>`, document basics, icons, feeds.
- `seo` — robots.txt, sitemaps, canonicals, structured data.
- `accessibility` — WCAG-aligned rules.
- `security` — TLS, HSTS, CSP, headers, cookies, SRI.
- `well-known` — standard paths under `/.well-known/`.
- `agent-readiness` — llms.txt, MCP, content signals, Link headers, markdown endpoints.
- `performance` — Core Web Vitals, caching, images, fonts.
- `privacy` — consent, GPC, third-party scripts, form minimisation.
- `resilience` — error pages, offline, redirects, installability.
- `i18n` — language, locale, direction, hreflang, formatting.

Call `get_categories()` for the live list with counts.

## Status contract

- **required** — the platform contract breaks without it (e.g., `<title>`, `<meta charset>`, HTTPS, HSTS once HTTPS is live and subdomain/TLS readiness is verified to avoid lock-out, alt text, real 404). Lead fixes with these.
- **recommended** — a modern site should do it (e.g., CSP, structured data, Open Graph, llms.txt).
- **optional** — context-dependent.
- **avoid** — outdated or harmful; flag when present.

Never silently upgrade `recommended` or contextual best practices (e.g., compression, AVIF/WebP, cache tuning) into hard launch blockers, and do not demote primary-standard `Avoid` findings (e.g., `X-UA-Compatible`) merely because `specification.website` lacks a topic page for them.

## Workflows

- **Audit a URL**: run `audit_url(url)` or `get_checklist({ status: "required" })` (add `recommended` for deeper audits), then pair with `web-spec-audit` for shell checks.
- **Delta check**: save `latest` from `get_changes()`; on the next audit call `get_changes({ since })` and re-audit only moved topics.
- **Browser support**: this spec defines **what** is required, not browser compatibility; pair with the MDN MCP server for Baseline and implementation details.
- **Topic absent**: check the site's `/considered/` index (`too-early`, `out-of-scope`, `too-narrow`) before assuming a gap.
