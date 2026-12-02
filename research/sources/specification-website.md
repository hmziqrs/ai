# Sources & Provenance: `specification-website`

## Upstream provenance

Adopted from the website's published Agent Skill:
- Skill URL: `https://specification.website/.well-known/agent-skills/specification-website/SKILL.md`
- Index entry: `/.well-known/agent-skills/index.json`
  - `sha256: 46e263c6c9b1ab557c6616b13293786a2ba1fb88ad425a530e86daf96bd6acad` (fetched 2026-11-05)
  - Earlier snapshot (2026-10-17): `sha256: 7070db105de9efc80aecd3cf5ccf3c232da7116dd182f022ea20e38631127dcd`
- Content licence: CC BY 4.0 (`https://creativecommons.org/licenses/by/4.0/`)
- Code licence: MIT
- Source repository: `https://github.com/jdevalk/specification.website`

## Local corrections checked live (2026-11-05)

- Handshake responses carry `Deprecation` and `Sunset` headers (`Sunset: Wed, 28 Jul 2027` on older protocol revisions `2025-11-25`, `2025-06-18`, `2025-03-26`).
- `/llms.txt` carried no digest fields when checked on 2026-11-05, although the site's Digest Fields page lists it.
- HSTS moved from recommended examples to `required`, matching `/checklist.md`.
- Pages have two or more primary `sources` in frontmatter, not 2–4 (19 of the 177 snapshot pages had 5–8).
- No `/considered/` entry used the `too-narrow` reason as of 2026-11-05.

## Non-runtime URLs removed from `SKILL.md`

- `https://specification.website/spec/<category>/` (HTML category index)
- `https://specification.website/rss.xml` (site change feed)
- `https://specification.website/sitemap-index.xml` (full URL sitemap)
- `https://specification.website/changelog/rss.xml` (typed changelog RSS feed)
- `https://specification.website/considered/` (evaluated & excluded standards with revisit conditions: `too-early`, `out-of-scope`, `too-narrow`)
- `https://mcp.mdn.mozilla.net/` (MDN MCP server for browser compatibility / Baseline lookups)
- `https://github.com/jdevalk/specification.website` (upstream source repo)
