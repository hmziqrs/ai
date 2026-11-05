---
name: parity-testing
description: Build and run reference-parity tests that compare a website clone with a versioned capture of its reference site, covering aria-snapshot structure matching, masked pixel diffs of static chrome, journey replay, per-archetype parity scores, and noise and sensitivity calibration.
---

# Reference Parity Testing

A parity test checks that a clone keeps the structure, layout and behaviour of the
reference site it reproduces. This skill covers capturing the reference, writing the
checks, calibrating them, and scoring them so that the implementation cannot pass by
editing the checks. Copy, logos and brand assets are out of scope; judge information
architecture, layout, components and interactions.

## When to Use

Use when building or auditing a clone of an existing site, when reference captures need
taking or refreshing, or when parity specs and thresholds need calibration. Behaviour
with no reference belongs in acceptance end-to-end tests; parity supplements them.

## Where Parity Sits in the Verification Ladder

Parity is one rung of a ladder. Each rung catches a different class of defect.

| Rung | Check | Written by | When | Effect |
| --- | --- | --- | --- | --- |
| L1 | Build, typecheck, lint, format | Foundations | Every cycle and CI | Blocks merge |
| L2 | Unit and integration tests for the change | Implementer, test first | Every cycle and CI | Blocks merge |
| L3 | Acceptance end-to-end, one per criterion | Test author, before implementation | Affected tests per cycle, all in CI | Blocks merge |
| L4 | Reference parity: aria structure, masked pixel diff of static chrome, journey replay | Recon plus test author | Touched routes per cycle, everything nightly | Blocks merge for touched routes |
| L5 | Budgets: accessibility and performance audits, bundle size, dependency audit, secret scan | Foundations | Nightly and before release | A red nightly opens a stop-the-line issue |
| L6 | Independent evaluation: skeptical reviewer with a calibrated rubric, vision judge, code review, security audit | Separate evaluator | Every cycle | Judged; high and medium findings block |

- Parity blocks merges for touched routes and runs in full nightly, so drift elsewhere
  still surfaces.
- Judged rungs (L6) never replace parity's pass or fail.
- The verifier is the ceiling. Weak parity checks get gamed, so build the checks before
  scaling the implementation. The C compiler work found the verifier had to be nearly
  perfect, with GCC as the oracle. Here the reference site plays that role.

## Compare Against a Versioned Capture

- Compare the clone with a versioned capture of the reference, never with the live site.
  A live reference drifts, and that drift would fail clone builds for reasons the clone
  did not cause.
- Capture each archetype instance chosen during discovery (two or three per archetype, or
  the only page of a one-page archetype) at viewport widths 1440, 768 and 390 px: a
  full-page screenshot, a Playwright aria snapshot, computed design tokens, links and meta
  tags, and the recorded journeys with their before and after snapshots.
- Write a manifest beside each capture: source URL, capture date, browser and test tool
  versions, viewport widths, font files, seed values and a content hash per file.
- Only the capture job reaches the reference site. Honour `robots.txt` and rate-limit
  crawling. Recapture on demand through one named command, never during a test run.
  Every recapture is a reviewed baseline change.
- Keep captures, specs, journeys, calibration records and the runner config on protected
  paths that implementation work may not edit, along with the discovery output (the
  `site-recon` skill's pack) that defines the archetypes. Enforce this with a CI path
  check on implementation diffs. The config needs protecting because one line there,
  `ignoreSnapshots: true`, passes every snapshot assertion.

```text
discovery/                         recon output: archetypes, data model, journeys (protected)
tests/parity/playwright.config.ts  parity runner config (protected)
tests/parity/specs/                parity specs and aria templates per archetype (protected)
tests/parity/captures/             versioned reference captures and manifests (protected)
tests/parity/journeys/             replayable journey definitions (protected)
tests/parity/calibration/          noise and sensitivity records (protected)
```

## Deterministic Capture Setup

Capture and clone run under the same setup. Work through this checklist before trusting
any result:

```text
[ ] Viewport widths 1440, 768 and 390 px, same device scale factor on both sides
[ ] Same browser build, OS image and font files for capture and comparison
[ ] Web fonts loaded before any screenshot (document.fonts.ready)
[ ] Animations and transitions disabled for screenshots (animations: 'disabled')
[ ] Caret hidden (caret: 'hide') and pointer parked off interactive elements
[ ] Dynamic regions masked: live clocks, counters, avatars, ads, rotating content
[ ] Seeded data: fixed fixtures, fixed random seed, fixed dates wherever text shows them
[ ] Wait for the data the archetype displays, not a fixed sleep
[ ] Manifest records viewport, browser, font list, seed and capture date
```

Copy-paste setup for one static region:

```ts
import { test, expect } from '@playwright/test';

test('header matches reference at 1440 px @pixel', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 768 });
  await page.goto('/catalogue');
  await page.evaluate(() => document.fonts.ready);
  await page.mouse.move(-1, -1);
  await expect(page.getByRole('banner')).toHaveScreenshot('catalogue-list-header-1440.png', {
    animations: 'disabled',
    caret: 'hide',
    mask: [page.getByRole('link', { name: /cart/i })],
    threshold: 0.05,
  });
});
```

Store each region's baseline as its stored capture under `tests/parity/captures/`. The
runner config sends baselines there and stops a run from writing them:

```ts
// tests/parity/playwright.config.ts
import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './specs',
  retries: 0,
  forbidOnly: true,
  updateSnapshots: 'none',
  expect: {
    toHaveScreenshot: { pathTemplate: 'captures/{arg}{ext}' },
    toMatchAriaSnapshot: { pathTemplate: 'specs/{arg}{ext}' },
  },
  use: { baseURL: process.env.PARITY_BASE_URL },
});
```

The named capture command runs the pixel specs against the reference, so baselines come
from the same code, masks and browser as the comparison:

```bash
# Capture: the only writer of pixel baselines, always aimed at the reference
PARITY_BASE_URL=https://reference.example npx playwright test -c tests/parity \
  --grep @pixel --update-snapshots=all --workers=1

# Comparison: the clone against the stored captures; writes nothing
PARITY_BASE_URL=http://localhost:3000 npx playwright test -c tests/parity
```

Each setting closes a path by which the clone grades itself:

- `updateSnapshots: 'none'`: in the default mode, a missing baseline or aria template is
  written from the page under test. That run fails and the next one passes against the
  clone. With `none` the run fails and writes nothing.
- `--grep @pixel`: `--update-snapshots=all` also rewrites any `.aria.yml` template it
  reaches into literal text, destroying the reviewed patterns.
- `retries: 0`: a check that passes on retry is noise, and Playwright exits 0 for it.
- Never point `-u` or a writing `--update-snapshots` mode at the clone.
- Mask locators must resolve on both sides. A test id exists only in the clone, so the
  reference baseline carries no mask at that spot and the comparison fails on the mask.

## Aria-Snapshot Structure Matching

This is the main verified signal. An aria snapshot records roles, names, heading levels
and children. Structure survives content changes that break text comparisons, so match
each archetype by role and structure rather than visible text.

Template for a catalogue-list archetype, in Playwright's YAML syntax:

```yaml
- banner:
  - link /.+/
  - navigation /Main|Site/:
    - /children: equal
    - link /.+/
    - link /.+/
    - link /.+/
- main:
  - heading /.+/ [level=1]
  - button /.+/
  - list:
    - /children: contain
    - listitem:
      - link /.+/
```

That whole-page form passes on `page.locator('body')` and fails on `page.getByRole('main')`,
whose scope holds no banner. Split it at its top-level nodes, one file per region, and
match each region through its own locator, so a template covers only the region that
discovery assigned to it. The template lives in a protected `.aria.yml` file:

```ts
await expect(page.getByRole('main')).toMatchAriaSnapshot({
  name: 'catalogue-list-main.aria.yml',
});
```

Region templates cannot see the order of regions, so a footer moved above the main region
passes all of them. Add one page-level template per archetype, matched on
`page.locator('body')`, listing the landmarks in reference order:

```yaml
- banner
- main
- contentinfo
```

Omit this template only where the reference has fewer than two landmarks: there is no order
to check, and an empty template fails on any page.

Rules for templates:

- Use regular expressions for content-bearing names (`/.+/`, `/\d+ results/`). Use exact
  names only for fixed chrome labels such as landmarks and form controls, never for copy.
- Pick the children mode by region. `contain` (the default) suits lists that may hold
  extra items, `equal` suits fixed slots such as primary navigation, and `deep-equal`
  suits only small fixed components. Set a repository default with
  `expect.toMatchAriaSnapshot.children`.
- Use only letters, digits and dashes before `.aria.yml`. Playwright sanitizes the name,
  so `name: 'catalogue-list.main.aria.yml'` resolves to `catalogue-list-main.aria.yml`.
  A reviewed file at the dotted path is never read. Without `updateSnapshots: 'none'`, a
  new template is generated from the clone and the next run passes against it.
- A single-node template matches at any depth inside its scope, so anchor it with the
  region's own locator. Several top-level nodes must share a parent and keep their order,
  which is what makes the landmark template work.
- A region whose structure differs by width (a navigation collapsed behind a button at
  390 px) gets one template per width.
- A template proves structure, not placement: an off-screen, zero-opacity link still
  matches. Layout claims need the pixel checks.
- Derive templates from the reference capture and review them. Never generate one from
  the clone, which would copy the implementation into the oracle.
- Playwright is one implementation. Any accessibility-tree dump can follow the same
  rules: role and name patterns, ordered children, explicit children modes.

## Pixel Diff of Static Chrome Only

Compare pixels only for chrome that should not change with content: the header, primary
navigation, footer and layout grid. Do not diff article bodies, live data cards, charts,
avatars or ad slots; aria structure covers those.

Mask dynamic content inside chrome (cart count, signed-in name, live banner) through the
`mask` option. Set limits per region, knowing what each one tolerates:

- Playwright's per-pixel `threshold` (perceived colour difference, 0 strict to 1 lax)
  defaults to 0.2, which is lax for parity. At 0.2 a header background changed from
  `#ffffff` to `#cbcbcb` counted no differing pixels; `#cacaca` was the first step to fail.
  At 0.05 the first failing step was `#f1f1f1`.
- The allowed differing share is `maxDiffPixelRatio` or `maxDiffPixels`. With both set, the
  smaller pixel count applies.
- The ratio's denominator is the whole image, masked pixels included, so a heavily masked
  region needs a tighter ratio. Convert each ratio to a pixel budget: on a 1440 x 64 header,
  0.002 allows 184 pixels, and removing a whole navigation link changed only 135.

The values below are examples; calibration sets the real ones.

| Region | Scope | Masked | `threshold` | Max differing pixel ratio |
| --- | --- | --- | --- | --- |
| Header | role `banner` | cart count, account name | 0.05 | 0.001 |
| Primary navigation | navigation named Main | none | 0.05 | 0.001 |
| Footer | role `contentinfo` | none | 0.05 | 0.001 |
| Layout grid | first viewport, content regions | all content regions | 0.05 | 0.002 |

A vision judge may rate the overall look of a clone against its capture. Report the
rating and its reasons as judged evidence. It is never the pass or fail signal.

## Journey Replay

Discovery records only safe journeys: navigate, tab, sort, filter, paginate, open a modal
and hover. Forms are never submitted and sign-in is never attempted. The reference
capture holds the aria snapshot before and after each step.

Replay each journey on the clone and compare structure at every step:

1. Load the clone in a fresh browser context with the setup above.
2. Record the target region's aria snapshot, run the step, and record it again. Select
   targets by role and name pattern, never by CSS class.
3. Pass the step when both snapshots match the reference's recorded snapshots and the
   change between them has the same structure. For example, list order changed while the
   item count stayed equal.

Template matches alone do not prove the change: a dead Sort button matches the same
template before and after the click. Where the reference's recorded snapshots differ,
assert that the clone's differ too:

```ts
const region = page.getByRole('main');
const before = await region.ariaSnapshot();
await page.getByRole('button', { name: /Sort|Order/ }).click();
await expect.poll(() => region.ariaSnapshot()).not.toBe(before);
```

```yaml
journey: catalogue-sort-then-filter
archetype: catalogue-list
steps:
  - id: sort
    action: click
    target: { role: button, name: /Sort|Order/ }
  - id: open-filters
    action: click
    target: { role: button, name: /Filter/ }
```

Hover steps compare only what they reveal. A failed step emits one `ERROR` line naming
the journey and step.

## Parity Score per Archetype

A parity check is one aria template match, one pixel region comparison, or one journey
step, at one instance and viewport width. Score each archetype separately:

```text
archetype score = passing checks / all checks in that archetype
```

Project target example:

```text
overall score       >= 95%   passing checks / all checks, every archetype
per-archetype score >= 90%   each archetype on its own
```

Both gates apply, because a large passing archetype can hide a failing one inside the
overall number. Scores measure progress and never waive a failing check: a run with any
failing check still exits non-zero, and the merge gate for touched routes needs every
check on those routes to pass. An archetype with no checks fails; 0 of 0 is not 100%.

Define checks only for what the reference has. A one-page site or archetype with no
navigation, footer or journey gets no such check: one written anyway fails, and one skipped
counts as failing. Read absence from the reference capture, never from the clone.

Report misses by archetype, with the failing check ids:

| Archetype | Score | Misses | Failing check ids |
| --- | --- | --- | --- |
| catalogue-list | 96.0% | 1 of 25 | `catalogue-list.nav.links` |
| product-detail | 88.0% | 3 of 25 | `product-detail.main.heading`, `product-detail.journey.sort`, `product-detail.header.pixels` |
| account-settings | 100.0% | 0 of 25 | none |
| **Overall** | **94.7%** | **4 of 75** | misses the 95% target |

## Calibration: Noise and Sensitivity

Calibrate before trusting any score. Noise: the reference compared with a fresh capture of
itself passes identically on every run. Sensitivity: a deliberately changed page fails the
check it targets. The run counts below are starting defaults for this procedure, not
figures from the sources; adjust them with evidence.

1. **Noise runs.** For each archetype instance, take a fresh capture of the reference ten
   times in the calibration environment and compare each one with the stored capture.
   Record each check's result per run and the largest pixel ratio per region. A passing
   assertion reports no count, so run pixel checks with `maxDiffPixels: 0` here. Playwright's
   message gives the pixel count and a ratio rounded up to two decimals, so compute the
   ratio yourself: count / (width x height).
2. **Set thresholds** above each region's largest noise value, with a recorded margin
   (default: twice that value). Keep the per-pixel `threshold` as strict as the noise runs
   allow, and raise it only on recorded evidence. Aria checks have no threshold: an aria
   failure in any noise run is a noise source to fix, not a number to raise.
3. **Remove noise at its source.** If any noise run fails, find the cause (a font that
   loads late, a data value, an animation, a timestamp) and fix it with the setup
   checklist or a mask.
4. **Sensitivity runs.** Create a fault-injected copy of the clone in a scratch location,
   one fault per case, never in the shipped clone. Default fault set:
   - remove one primary navigation link (aria)
   - change one heading from level 1 to level 2 (aria)
   - move the footer above the main region (layout-grid pixels and the landmark template;
     the footer's own region checks still pass)
   - shift the header background colour by a small step such as `#ffffff` to `#e8e8e8`
     (pixel); a loud colour fails at any `threshold` and so proves nothing about it
   - remove a clickable target that a journey depends on (journey)
   - make a journey's control do nothing while leaving it in place (journey)

   Run each fault three times. Each must fail its intended check on all three runs, and the
   unfaulted copy must pass that same check; a check that is already red proves nothing.
   Leave out a fault only when the reference lacks its target, and record why; never
   because no check caught it.
5. **Record** to `tests/parity/calibration/`: environment (OS, browser, runner, fonts,
   viewports, seed), noise results per check, largest noise value per region, thresholds
   with margin, each seeded fault and the check that caught it, and the reviewer.
6. **Re-calibrate** after changes to fonts, seed data, viewports, browser, OS image or the
   capture method. Re-calibration is a reviewed change to the record.

## Output Hygiene

- Print one summary line, then one `ERROR <id> <reason>` line per failing check, each
  reason on one line. Full logs (aria diffs, pixel diff images, journey traces, the run
  manifest) go to a per-run directory, never to the console.
- Iterate with a `--fast` flag on the parity runner (a wrapper you write; Playwright has no
  such option), a seeded sample of one instance per archetype plus every route the change
  touches. Run the full suite at the gate: nightly, and for merges that touch parity
  routes. Only full-suite scores count toward targets.
- Exit non-zero on any failing or skipped check. Playwright alone exits 0 when tests are
  skipped, or when a test passes on retry, so the wrapper reads `stats.skipped` and
  `stats.flaky` from the JSON reporter.

```text
parity: overall 94.7% (71/75), target 95%; below 90%: product-detail 88.0%
ERROR catalogue-list.nav.links expected 3 navigation links, got 2
ERROR product-detail.main.heading expected heading level 1, got level 2
ERROR product-detail.journey.sort list unchanged after sort, reference order changed
ERROR product-detail.header.pixels header ratio 0.0041 above max 0.0010, cart count not masked
```

## Anti-Gaming Rules

- The builder never edits parity specs, captures, masks, thresholds, journey files, the
  runner config or calibration records. A CI path check enforces this on every
  implementation diff.
- A changed baseline is its own reviewed change, with the reason, the before and after
  images or snapshots, and a reviewer who did not write the implementation.
- Never loosen a threshold, add a mask or drop a check to turn a run green. A mask is
  allowed only for content the reference itself varies, recorded in the manifest with
  its reason.
- Never regenerate an aria template from the clone. Templates come from the reference.
- Explain each failure with evidence as a clone defect, reference drift or harness noise.
  Reference drift triggers a separate recapture change; harness noise triggers calibration.
- A skipped check counts as failing until restored. A check weakened to pass is a
  regression of the verifier, not progress on the clone.

## Grounded in

Discovery and calibration steps are attributed to the repository's parity design study
under `research/`, the provenance record; this skill does not require loading it, and that
attribution is unverified (not re-read in the 2026-11-05 audit). Playwright behaviour stated
here, including the colour steps, pixel counts, name sanitizing, update-mode paths and exit
codes, was reproduced on Playwright 1.64.1 with Chrome against a local fixture on that date,
or read from that version's source. Key sources:

- Anthropic, [Harness design for long-running application development](https://www.anthropic.com/research/harness-design-long-running-apps): a separate evaluator uses Playwright, hard thresholds and a calibrated rubric, since self-evaluation is lenient.
- Anthropic, [Building a C compiler with a team of parallel Claudes](https://www.anthropic.com/research/building-c-compiler): the verifier must be nearly perfect, GCC served as the oracle, output is kept short and logged to files, and a sampled `--fast` suite runs during iteration.
- Anthropic, [Effective harnesses for long-running agents](https://www.anthropic.com/research/effective-harnesses-for-long-running-agents): browser checks run as a user would, and agents may only flip a pass flag in the feature list, which is kept as JSON because models rewrite it less often.
- Playwright, [Aria snapshots](https://playwright.dev/docs/aria-snapshots): template syntax, regular expression names, children matching modes, single-node matching at any depth, separate `.aria.yml` files.
- Playwright, [Visual comparisons](https://playwright.dev/docs/test-snapshots): thresholds, style overrides, environment consistency, baseline updates.
- Playwright, [PageAssertions API](https://playwright.dev/docs/api/class-pageassertions) and [LocatorAssertions API](https://playwright.dev/docs/api/class-locatorassertions): the `mask`, `animations`, `caret`, `threshold` and `maxDiffPixelRatio` options.
- Playwright, [TestConfig API](https://playwright.dev/docs/api/class-testconfig): `updateSnapshots` modes, `ignoreSnapshots`, `retries`, `forbidOnly` and snapshot path templates.
