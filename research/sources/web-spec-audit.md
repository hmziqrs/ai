# Sources & Provenance: `web-spec-audit`

## Upstream provenance

Offline audit checklists distilled from The Website Specification by Joost de Valk and contributors:
- Canonical spec base: `https://specification.website/spec/`
- MCP endpoint: `https://mcp.specification.website/mcp`
- Content licence: CC BY 4.0 (`https://creativecommons.org/licenses/by/4.0/`)
- Code licence: MIT
- Source repository: `https://github.com/jdevalk/specification.website`

## Corpus & delta notes

- Distilled from a 2026-10-17 corpus of 182 fetched spec pages (177 in `<category>/` folders plus 5 in `meta/`, totaling 807 quote blocks → 709 deduplicated entries across 10 category references).
- Status counts on 2026-10-17: 36 Required / 87 Recommended / 48 Optional / 6 Avoid = 177.
- Live checklist on 2026-11-05: 178 topics (36 / 87 / 49 / 6) after adding Optional `agent-readiness/universal-commerce-protocol`.
- `get_changes({ since: "2026-10-17" })` on 2026-11-05 returned 5 entries (`content-signals`, `robots-for-ai-crawlers`, `image-optimization`, `scroll-driven-animations`, `universal-commerce-protocol`).

## Per-category canonical spec URLs

- `https://specification.website/spec/foundations/<slug>/`
- `https://specification.website/spec/seo/<slug>/`
- `https://specification.website/spec/accessibility/<slug>/`
- `https://specification.website/spec/security/<slug>/`
- `https://specification.website/spec/well-known/<slug>/`
- `https://specification.website/spec/agent-readiness/<slug>/`
- `https://specification.website/spec/performance/<slug>/`
- `https://specification.website/spec/privacy/<slug>/`
- `https://specification.website/spec/resilience/<slug>/`
- `https://specification.website/spec/i18n/<slug>/`

## External scanners & registries referenced

- W3C Feed Validator: `https://validator.w3.org/feed/`
- PageSpeed Insights (CrUX): `https://pagespeed.web.dev`
- IANA Well-Known URIs Registry: `https://www.iana.org/assignments/well-known-uris/well-known-uris.xhtml`
- IANA Link Relations Registry: `https://www.iana.org/assignments/link-relations/link-relations.xhtml`
- NodeInfo schema: `http://nodeinfo.diaspora.software/ns/schema/2.0`
- Googlebot UA reference: `http://www.google.com/bot.html`
- Schema.org namespace (used in JSON-LD): `https://schema.org`
- XHTML namespace (used in sitemap `xmlns:xhtml`): `http://www.w3.org/1999/xhtml`

## Scanner & Registry Domains Extracted from `references/*.md`
- `iana.org/assignments/link-relations/` (IANA Link Relations Registry)
- `ssllabs.com/ssltest` (Qualys SSL Labs)
- `csp-evaluator.withgoogle.com` (Google CSP Evaluator)
- `securityheaders.com` (SecurityHeaders)
- `hstspreload.org` (HSTS Preload List)
- `permissionspolicy.com` (Permissions-Policy checker)
- `stat.ripe.net` (RIPEstat RPKI validation)
- `securitytxt.org` (security.txt generator)
- `http3check.net` (HTTP/3 checker)
- `ipinfo.io` (IP geolocation lookup)
- `Internet.nl` (TLS/IPv6/RPKI compliance scanner)
- `crt.sh` (Certificate Transparency log lookup)
- `testssl.sh` (TLS cipher/protocol scanner)
- `web.dev` (CSP/strict-dynamic guidance)
