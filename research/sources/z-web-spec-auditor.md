# z-web-spec-auditor — Extracted URLs and Audit Notes

URLs and live-corpus details extracted from `harness/zcode/agents/z-web-spec-auditor.md` when slimming the agent to route via `web-spec-audit` and `specification-website`:

- **Specification site & MCP server**:
  - Website Specification: `https://specification.website` (by Joost de Valk; code MIT, content CC-BY-4.0)
  - MCP server (v0.2.0, Streamable HTTP, stateless, no auth, open CORS, protocol `2026-07-28`): `https://mcp.specification.website/mcp`
    - Tools: `get_checklist`, `get_categories`, `list_topics`, `get_topic`, `search`, `get_changes`; prompt: `audit_url`
  - Published Agent Skill endpoint: `/.well-known/agent-skills/specification-website/SKILL.md` (sha256 `7070db105de9efc80aecd3cf5ccf3c232da7116dd182f022ea20e38631127dcd`)
  - Spec topic pages: `https://specification.website/spec/<category>/<topic>/` and `https://specification.website/spec/` (OKF v0.2 bundle)
- **Check counts**: 178 checks live (2026-11-05) / 177 checks in 2026-10-17 snapshot (36 Required, 87 Recommended, 49 Optional, 6 Avoid); 709 detailed checks across 10 categories in `web-spec-audit/references/`.
- **External scanners referenced**:
  - `pagespeed.web.dev` (PageSpeed Insights / CrUX API)
  - `ssllabs.com/ssltest` (Qualys SSL Labs)
  - `Internet.nl` (TLS / IPv6)
  - `validator.schema.org` (JSON-LD)
  - `validator.w3.org/feed` (RSS/Atom feeds)
  - `csp-evaluator.withgoogle.com` (CSP)
  - `stat.ripe.net` (RPKI validity)
  - `crt.sh` (subdomain certificate enumeration)
- **Removed inline sections**: ~200 lines of duplicated per-category checklists (Foundations, SEO, Accessibility, Security, Well-Known URIs, Agent Readiness, Performance, Privacy, Resilience, Internationalisation) and `references/deep/` routing, which live in `web-spec-audit`.
