# Sources: site-recon

Extracted from `product/site-recon/SKILL.md`.

## References

- RFC 9309: Robots Exclusion Protocol (robots.txt matching, unavailable/unreachable rules, redirects, caching, access-authorization caveat): https://www.rfc-editor.org/rfc/rfc9309
- RFC 9110: HTTP Semantics, section 10.2.3 (`Retry-After`): https://www.rfc-editor.org/rfc/rfc9110
- Joint statement on data scraping and the protection of privacy (24 August 2023, publicly accessible personal data; not legal advice): https://www.priv.gc.ca/en/opc-news/speeches/2023/js-dc_20230824/
- Playwright: Aria snapshots (aria template used in parity specs): https://playwright.dev/docs/aria-snapshots
- Anthropic: *Building effective agents* (parallel-worker pattern for explorer and summariser roles): https://www.anthropic.com/research/building-effective-agents
- Anthropic: *How we built our multi-agent research system* (fanning out workers and merging results): https://www.anthropic.com/research/multi-agent-research-system
- agent-browser (command help and changelog; tested against 0.41.2, `network` filters/request need 0.22.0+): https://github.com/vercel-labs/agent-browser

## Notes

Numeric limits in the skill (rate, page cap, pagination, Jaccard start 0.8, clusters) are project defaults, not figures from these sources. Example URL `https://bench.example` was replaced with `<target-url>`.
