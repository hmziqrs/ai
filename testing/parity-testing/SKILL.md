---
name: parity-testing
description: Build and run reference-parity tests comparing a website clone against versioned reference captures using aria-snapshot structure matching, masked static-chrome pixel diffs, journey replay, per-archetype scoring, and noise/sensitivity calibration.
---

# Reference Parity Testing

Verify that a clone preserves the reference site's information architecture, layout, components, and interactions—never its copy, logos, or brand assets. Acceptance E2E tests cover behavior without a reference; parity supplements them.

## Verification Ladder & Protected Paths

| Rung | Check | When | Effect |
|---|---|---|---|
| L1 | Build, typecheck, lint, format | Every cycle & CI | Blocks merge |
| L2 | Unit & integration tests | Every cycle & CI | Blocks merge |
| L3 | Acceptance E2E (1 per AC) | Affected per cycle, all in CI | Blocks merge |
| L4 | **Reference parity** (aria, chrome pixels, journeys) | Touched routes/cycle, all nightly | Blocks merge (touched) |
| L5 | Budgets (a11y, perf, bundle, deps, secrets) | Nightly & pre-release | Opens stop-the-line issue |
| L6 | Independent evaluation (rubric, vision, security) | Every cycle | High/med findings block |

Keep all parity assets on **protected paths** enforced by a CI diff check so builders cannot weaken the oracle:
- `discovery/` — recon output: archetypes, data model, journeys
- `tests/parity/playwright.config.ts` — parity runner config
- `tests/parity/specs/` — parity specs and `.aria.yml` templates
- `tests/parity/captures/` — versioned reference captures and manifests
- `tests/parity/journeys/` and `tests/parity/calibration/` — journey defs and noise/sensitivity records

## Deterministic Capture & Runner Setup

Compare only against versioned captures (1440, 768, 390 px), never the live site. Checklist before trusting results:
- [ ] Identical viewports (1440, 768, 390), device scale factor, browser build, OS image, and font files
- [ ] `document.fonts.ready`, `animations: 'disabled'`, `caret: 'hide'`, pointer parked (`mouse.move(-1, -1)`)
- [ ] Dynamic regions masked; fixed seed data/dates; wait on data, never fixed sleeps; manifest records metadata & hashes

```ts
// tests/parity/playwright.config.ts
export default defineConfig({
  testDir: './specs', retries: 0, forbidOnly: true, updateSnapshots: 'none',
  expect: {
    toHaveScreenshot: { pathTemplate: 'captures/{arg}{ext}' },
    toMatchAriaSnapshot: { pathTemplate: 'specs/{arg}{ext}' },
  },
  use: { baseURL: process.env.PARITY_BASE_URL },
});
```

```bash
# Capture baselines (reference only) vs Comparison (clone, writes nothing)
PARITY_BASE_URL=<reference-url> npx playwright test -c tests/parity --grep @pixel --update-snapshots=all --workers=1
PARITY_BASE_URL=<clone-url> npx playwright test -c tests/parity
```

`updateSnapshots: 'none'` and `retries: 0` prevent the clone from writing baselines or masking flaky checks. `--grep @pixel` prevents `--update-snapshots=all` from overwriting `.aria.yml` regex patterns with literal text. Mask locators must resolve on both reference and clone (avoid clone-only test IDs).

## Aria-Snapshot Structure Matching

Aria snapshots are the primary signal because structure survives content changes:
- Split templates by region (`.aria.yml` per locator) plus one `body` landmark-order template (omit only if <2 landmarks):
  ```yaml
  - banner
  - main
  - contentinfo
  ```
- Use regex (`/.+/`, `/\d+ results/`) for content names; exact names only for fixed chrome labels.
- Choose children mode per region: `contain` (lists), `equal` (fixed nav), `deep-equal` (small fixed components).
- Use only `[a-z0-9-]` before `.aria.yml` when using Playwright's managed snapshot path resolver (it strips dots during template lookup; custom `snapshotPathTemplate` or explicit path loading avoids this). Create width-specific templates when layout collapses (e.g. 390 px). Never generate templates from the clone.

## Pixel Diff of Static Chrome Only

Diff only static chrome (header, primary nav, footer, layout grid), masking dynamic slots (`mask` option). Playwright's default `threshold: 0.2` is too lax; start near `0.05` and calibrate `threshold` and `maxDiffPixelRatio` / `maxDiffPixels` per region size and font rendering (a small 48px nav strip has a very different pixel denominator than a full-viewport grid, and ratios are computed over the whole image including masked pixels). A vision judge is L6 judged evidence only—never a pass/fail gate.

| Region | Scope | Masked | `threshold` | Max diff ratio |
|---|---|---|---|---|
| Header | role `banner` | cart count, account name | 0.05 | 0.001 |
| Primary nav | navigation named Main | none | 0.05 | 0.001 |
| Footer | role `contentinfo` | none | 0.05 | 0.001 |
| Layout grid | first viewport | all content regions | 0.05 | 0.002 |

## Journey Replay

Replay safe `site-recon` journeys (`navigate`, `tabs`, `sort`, `filter`, `paginate`, `modal`, `hover`) using role+name locators in a fresh context. Compare before/after aria snapshots and assert state actually changed when the reference changed:

```ts
const before = await region.ariaSnapshot();
await page.getByRole('button', { name: /Sort|Order/ }).click();
await expect.poll(() => region.ariaSnapshot()).not.toBe(before);
```

## Parity Score per Archetype

Score = `passing checks / all checks in archetype` (one check = one aria template, pixel region, or journey step at one instance/viewport). Example targets: **overall >= 95%** and **per-archetype >= 90%**. Define checks only for elements present in the reference; 0/0 fails, and any failing or skipped check exits non-zero.

## Calibration: Noise and Sensitivity

1. **Noise baseline:** capture the reference across repeated runs (e.g., 5–10 runs) with `maxDiffPixels: 0`; compute `count / (width * height)` and set thresholds with margin while keeping the table floor (`max(table floor, 2x max noise)`) so a zero-noise run does not produce a literal `0` clone-vs-reference tolerance. Fix any aria or pixel noise at its source (fonts, masks, animations).
2. **Sensitivity probes (in scratch):** inject targeted single-fault cases (remove nav link, `h1`->`h2`, reorder landmark, subtle header bg shift `#ffffff`->`#e8e8e8`, remove/no-op journey control) and run them through the actual `toHaveScreenshot` / `toMatchAriaSnapshot` assertions (not just DOM/CSS checks) to confirm each fails its target check while unfaulted passes.
3. Record environment, noise, thresholds, fault results, and reviewer in `tests/parity/calibration/`. When environment, fonts, browser, OS, or seed data change, run proportional recalibration scoped to the affected viewports and chrome regions.

## Output Hygiene & Anti-Gaming

Print one summary line + one-line `ERROR <id> <reason>` per failure; write full diffs/traces to a per-run log directory. Support `--fast` (1 instance/archetype + touched routes) for iteration; run full suite at gate/nightly. Wrap Playwright to exit non-zero if JSON `stats.skipped > 0` or `stats.flaky > 0`:
```text
parity: overall 94.7% (71/75), target 95%; below 90%: product-detail 88.0%
ERROR catalogue-list.nav.links expected 3 navigation links, got 2
ERROR product-detail.main.heading expected heading level 1, got level 2
```
Builders never edit protected paths. Baseline updates require a separate reviewed PR with before/after evidence. Never loosen thresholds, add masks for clone defects, or skip checks to go green.
