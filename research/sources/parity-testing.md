# Sources: parity-testing

Extracted from `testing/parity-testing/SKILL.md`.

## Provenance & Audit Notes

- Playwright behavior stated in the skill (colour steps, pixel counts, name sanitizing, update-mode paths, exit codes) was reproduced on Playwright 1.64.1 with Chrome against a local fixture on 2026-11-05, or read from that version's source.

## References

- Anthropic, *Harness design for long-running application development* (separate evaluator using Playwright, hard thresholds, calibrated rubric): https://www.anthropic.com/research/harness-design-long-running-apps
- Anthropic, *Building a C compiler with a team of parallel Claudes* (nearly perfect verifier with GCC as oracle, short output + file logs, sampled `--fast` suite): https://www.anthropic.com/research/building-c-compiler
- Anthropic, *Effective harnesses for long-running agents* (browser checks as a user, JSON feature list with protected spec): https://www.anthropic.com/research/effective-harnesses-for-long-running-agents
- Playwright, *Aria snapshots* (template syntax, regex names, children matching modes, single-node matching at any depth, separate `.aria.yml` files): https://playwright.dev/docs/aria-snapshots
- Playwright, *Visual comparisons* (thresholds, style overrides, environment consistency, baseline updates): https://playwright.dev/docs/test-snapshots
- Playwright, *PageAssertions API* and *LocatorAssertions API* (`mask`, `animations`, `caret`, `threshold`, `maxDiffPixelRatio`): https://playwright.dev/docs/api/class-pageassertions and https://playwright.dev/docs/api/class-locatorassertions
- Playwright, *TestConfig API* (`updateSnapshots` modes, `ignoreSnapshots`, `retries`, `forbidOnly`, snapshot path templates): https://playwright.dev/docs/api/class-testconfig

## Notes

Example URLs `https://reference.example` and `http://localhost:3000` were replaced with `<reference-url>` / `<clone-url>` (or `<target-url>`).
