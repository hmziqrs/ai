---
name: parity-testing
description: Build and run reference-parity tests comparing a website clone against versioned reference captures using aria-snapshot structure matching, masked static-chrome pixel diffs, journey replay, per-archetype scoring, and noise/sensitivity calibration.
---

# Reference Parity Testing

Verify that a clone preserves the reference site's information architecture, layout, components, and interactions—never its copy, logos, or brand assets. Acceptance E2E tests cover behavior without a reference; parity supplements them.

For an interactive reference flow in scope, include a test that performs a recorded user action and asserts its expected result. A heading, visible button, or initial snapshot only verifies the starting state.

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

Compare against versioned captures. Pin the Playwright package and browser revision, the CI image or OS build, font files with hashes, and the viewport/device scale. Match locale, timezone, color scheme, and motion preference. Seed data and time with agreed fixtures. Wait for a user-visible readiness signal, `document.fonts.ready`, and visible images relevant to the capture. Disable screenshot animations, hide the caret, and park the pointer away from hover-sensitive elements.

Before all measurements, verify the document status and final URL against the route contract. `page.goto()` can return a 200 from a fallback or login page after following redirects. Compare the final pathname and relevant query parameters on the expected origin. Walk `response.request().redirectedFrom()` to require the declared hop sequence when redirects are part of the contract. Missing response, wrong status or destination, or failed readiness fail the test before any snapshot comparison.

Require a route-specific ready control inside `main` before comparing shared chrome. A generic heading can also appear on a login page served at the requested URL. If loading uses an opacity animation, wait for the route's explicit settled state, such as `aria-busy="false"` on a region that sets `aria-busy` during loading and an enabled primary action. Test a same-URL fallback and a loader that never settles. Both must fail before shared chrome is scored.

For a route with shared chrome and an interactive main region, adapt the [checkout example](#checkout-example) using the recorded main structure, action, and result. Keep this spec alongside the chrome checks. Calibrate it with a page that has the right URL and controls but lacks a required landmark or section, and with a control that toggles without updating the recorded result. Each fault must fail its own assertion.

```ts
// tests/parity/playwright.config.ts
import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './specs', retries: 0, forbidOnly: true, updateSnapshots: 'none',
  expect: {
    toHaveScreenshot: {
      pathTemplate: 'captures/{projectName}/{testFilePath}/{arg}{ext}',
      animations: 'disabled',
      caret: 'hide',
    },
    toMatchAriaSnapshot: {
      pathTemplate: 'specs/{projectName}/{testFilePath}/{arg}{ext}',
    },
  },
  use: {
    baseURL: process.env.PARITY_BASE_URL,
    browserName: 'chromium',
    deviceScaleFactor: 1,
    locale: 'en-US',
    timezoneId: 'UTC',
    colorScheme: 'light',
    reducedMotion: 'reduce',
  },
  projects: [
    { name: 'wide', use: { viewport: { width: 1440, height: 900 } } },
    { name: 'medium', use: { viewport: { width: 768, height: 1024 } } },
    { name: 'narrow', use: { viewport: { width: 390, height: 844 } } },
  ],
});
```

Use locale, timezone, and capture sizes from the reference manifest when they differ from this example. Include `projectName` or an equally distinct baseline name so breakpoint captures cannot overwrite each other.

```bash
# Capture baselines (reference only) vs Comparison (clone, writes nothing)
PARITY_BASE_URL="$REFERENCE_URL" npx playwright test -c tests/parity/playwright.config.ts --grep @pixel --update-snapshots=all --workers=1
PARITY_BASE_URL="$CLONE_URL" npx playwright test -c tests/parity/playwright.config.ts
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

Diff specific static chrome regions such as the header, primary nav, or footer. Mask only named nondeterministic slots, such as a changing badge value. Keep headings, controls, and layout edges visible. When a whole area is intentionally out of scope for pixels, capture a narrower region and check the essential structure separately. Calibrate `threshold` and the allowed pixel count or ratio per region. The ratio denominator includes masked pixels. A vision judge is separate supporting evidence.

| Region | Scope | Masked | `threshold` | Max diff ratio |
|---|---|---|---|---|
| Header | role `banner` | cart count, account name | 0.05 | 0.001 |
| Primary nav | navigation named Main | none | 0.05 | 0.001 |
| Footer | role `contentinfo` | none | 0.05 | 0.001 |
| Layout frame | stable container edge or divider | none | 0.05 | 0.002 |

## Journey Replay

Replay safe `site-recon` journeys (`navigate`, `tabs`, `sort`, `filter`, `paginate`, `modal`, `hover`) using role+name locators in a fresh context. Verify the starting state, activate the recorded control, and assert the expected user-visible result. An arbitrary snapshot change can come from unrelated updates. For example, with fixed seed data:

```ts
const rows = page.getByRole('list', { name: 'Results' }).getByRole('listitem');
await expect(rows).toHaveText(['Beta', 'Alpha']);
await page.getByRole('button', { name: 'Sort by name', exact: true }).click();
await expect(rows).toHaveText(['Alpha', 'Beta']);
```

Compare the post-action region with the recorded reference structure when available. Keep this gate alongside product acceptance tests.

### Checkout example

Place this in a checkout parity spec and run it with the parity config. This example uses a seeded cart, a direct checkout URL, and a shipping selection that updates the total. Adapt the selectors, prices, and route contract to the recorded reference.

```ts
import { expect, test, type Page } from '@playwright/test';

export async function verifyCheckoutParity(page: Page, expectedUrl: URL) {
  const response = await page.goto(expectedUrl.href);
  if (!response) throw new Error(`Expected a checkout document at ${expectedUrl.pathname}`);
  expect(response.status()).toBe(200);
  expect(response.request().redirectedFrom()).toBeNull();
  expect(page.url()).toBe(expectedUrl.href);

  const main = page.getByRole('main');
  const express = main.getByRole('radio', { name: 'Express', exact: true });
  const total = main.getByRole('status', { name: 'Order total' });
  await expect(main).toHaveAttribute('aria-busy', 'false');
  await expect(express).toBeVisible();
  await expect(express).toBeEnabled();
  await expect(main).toMatchAriaSnapshot(`
    - heading "Checkout" [level=1]
    - region "Order summary"
    - group "Shipping":
      - radio "Standard" [checked]
      - radio "Express"
    - status "Order total"
  `);

  await expect(total).toHaveText('$20.00');
  await express.check();
  await expect(total).toHaveText('$25.00');
}

test('checkout structure and shipping outcome @journey', async ({ page, baseURL }) => {
  if (!baseURL) throw new Error('Set the parity runner baseURL');
  await verifyCheckoutParity(page, new URL('/checkout', baseURL));
});
```

## Parity Score per Archetype

Score = `passing checks / all checks in archetype` (one check = one aria template, pixel region, or journey step at one instance/viewport). Establish the expected inventory before the run. Report percentages for triage. The merge gate still fails on a failed, skipped, or missing required check, including an empty run. Report genuine scope exclusions separately.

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
