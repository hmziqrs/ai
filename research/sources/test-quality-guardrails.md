# Sources: test-quality-guardrails

Extracted from `coding/test-quality-guardrails/SKILL.md`.

## Primary References

- OpenAI, *Codex best practices* (tests when needed, verification, and review): https://developers.openai.com/codex/learn/best-practices
- podstr `.cursorrules` (optional explicit-request generation policy): https://github.com/derekross/podstr/blob/main/.cursorrules
- Mark Larah, *Test Slop* (focused tests at observable boundaries): https://blog.larah.me/test-slop/
- Meta Hermes, `CLAUDE.md` (diagnose and review regenerated expectations): https://github.com/facebook/hermes/blob/static_h/CLAUDE.md
- Mitchell Hashimoto, *My AI Adoption Journey* (filtered verification): https://mitchellh.com/writing/my-ai-adoption-journey
- Flightplanner (maintain tests against an intended specification): https://endor.dev/blog/introducing-flightplanner

## Supporting References

- Cursor rules guidance (avoid padding with commands agents already know): https://cursor.com/docs/context/rules
- Cursor forum report (infinite test retry loop): https://forum.cursor.com/t/cursor-doing-an-infinite-number-of-tests/155514
- HN discussion (selective checks with nightly full-suite backstop): https://news.ycombinator.com/item?id=45151447
- Claude Code best practices (Stop hooks): https://code.claude.com/docs/en/best-practices
- Verify-gate example (protecting check command configuration as well as tests): https://dev.to/elijahmanlockedin112/claude-code-said-done-my-tests-said-otherwise-heres-the-20-line-fix-jc
- Zenn / QDHE (hash checks for frozen acceptance tests): https://zenn.dev/belka_dolphin/articles/c885376e01b59d
