# Sources: test-quality-audit

Extracted from `coding/test-quality-audit/SKILL.md` and `coding/test-quality-audit/references/mutation-probes.md`.

## Primary References

- Test oracle generation (intent-derived expectations): https://arxiv.org/abs/2601.05542
- ISSTA replication study (limits of coverage and mutation metrics): https://arxiv.org/abs/2607.22880
- Senko Rašić, *Improving AI-generated tests using mutation testing* (bounded mutation diagnostics, separate code-only fault-proposal sessions): https://blog.senko.net/improving-ai-generated-tests-using-mutation-testing
- MUTGEN (mutation feedback to improve tests): https://arxiv.org/abs/2506.02954
- Mutation study (invalid, non-compiling, and duplicate mutants): https://arxiv.org/abs/2406.09843
- TDD Buddy, *Characterization Tests Are How Agents Enter Legacy Code* (review and triage of captured behavior: Keep/Promote/Flag/Delete): https://tddbuddy.com/blog/characterization-tests-are-the-on-ramp/
- Meta Hermes, `CLAUDE.md` (understand failures before updating tests): https://github.com/facebook/hermes/blob/static_h/CLAUDE.md
- Mark Larah, *Test Slop* (reduce redundant, brittle generated tests): https://blog.larah.me/test-slop/

## Supporting References

- Zenn / QDHE (risk-based audit framing): https://zenn.dev/belka_dolphin/articles/c885376e01b59d
- ClickHouse `.claude/CLAUDE.md` (cost constraints): https://github.com/ClickHouse/ClickHouse/blob/master/.claude/CLAUDE.md
- Simon Willison, *First run the tests* (baseline practice): https://simonwillison.net/guides/agentic-engineering-patterns/first-run-the-tests/
- Habr (tautological testing): https://habr.com/ru/articles/1073708/
- VibeCheck (assertion quality findings): https://arxiv.org/abs/2609.05978
- DBMS flakiness study: https://arxiv.org/abs/2601.08998
- Over-mocking study: https://arxiv.org/abs/2602.00409
- Mark Seemann, *AI-Generated Tests as Ceremony* (seeing tests fail): https://blog.ploeh.dk/2026/01/26/ai-generated-tests-as-ceremony/
- Zenn / ababup1192 (defect detection by test level): https://zenn.dev/ababup1192/articles/77b844dcfc1529
- Zenn / shune (1,310 green tests / missing assembled-system check): https://zenn.dev/shune/articles/54501fc4fd6398
- iTerm2 `CLAUDE.md` (project-specific live harness example): https://github.com/gnachman/iTerm2/blob/master/CLAUDE.md
