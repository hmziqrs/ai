---
name: prd-authoring
description: Author or amend a product requirements document that agents build from, using staged expansion, stable IDs, Given/When/Then acceptance criteria, and lint/critic gates.
---

# PRD Authoring for Agent-Built Products

Grow requirements top-down from a one-line goal to tasks an agent finishes in one cycle. Expand one level per stage and keep delivery status out of the spec.

## 1. Staged Pipeline & Depth

Each stage expands one level; on gate failure, rerun only that stage. Planning needs no tracker credentials or product code and does not authorize implementation.

| Stage | Input | Output | Gate |
|---|---|---|---|
| S0 Scope | Prompt & files | Phases, scope, detail level, milestones | Matches request |
| S1 Evidence | Reference site or domain | Discovery pack (`site-recon`) or sourced research | Requested behaviors covered |
| S2 Overview (L0) | Goal & evidence | `prd/prd.md` | Overview lint & critics |
| S3 Sections (L1-2) | Overview & slice | `prd/sections/<CODE>.md`, data/design contracts | Section lint & consistency |
| S4 Exec tests | Criteria & scaffold | `tests/acceptance/`, `tests/parity/` (`parity-testing`) | Verified against scaffold/ref |
| S5 Tasks (L3) | Features & code | Tasks, deps, criteria, check paths | DAG, size & coverage lint |

- **Upfront:** decompose every requested feature now (mark unknown paths/architecture as assumptions).
- **Rolling:** plan first two milestones; decompose the next when its predecessor is ~70% done.
- **Selected scope:** decompose one section/feature independently with stable IDs and dependency refs; split features needing >8 tasks.
- **Small amendments:** use the existing section, format, and check vocabulary. Return the smallest diff that covers the agreed outcomes and related dependency references. An outcome such as keyboard activation leaves the interaction design open unless the brief specifies it. If no ID inventory was supplied, use the next-free ID symbolically and flag it for resolution against the PRD.
- **Decision-dependent work:** keep the approved dependency graph, IDs, and milestone assignments unchanged until their owner authorizes a change. Record the conflicting edges, the milestone ordering impact, the deciding role, and the IDs it blocks. Offer conditional options in the decision note; put only approved edges and assignments into requirements or tasks. Write independently testable criteria now and defer outcomes that depend on unresolved access, eligibility, retention, or scheduling.

## 2. Levels, Size Rules & Identifiers

| Level | Name | Scope | Size rule |
|---|---|---|---|
| 0 | Root | Vision, journeys, scope, NFRs, arch, milestones, index, done | 1 per product |
| 1 | Section | Capability area + Foundations (`FND`) | 4–10 per product; 2–8 features |
| 2 | Feature | One demoable user-observable behavior | Up to 10 ACs and 8 tasks; minimum counts are advisory |
| 3 | Task | One agent cycle (1 area, 1 PR) | `S` <=150 or `M` <=300 lines; no `L` |

- **IDs:** Section `^[A-Z]{2,4}$` (`LB`), Feature `<CODE>-<n>` (`LB-2`), Task `<feature>.<n>` (`LB-2.4`), Criterion `<feature>.AC<n>` (`LB-2.AC3`), Assumption `A-<nnn>`, ADR `ADR-<nnn>`, Journey `J<n>`, Discovery `arch:<slug>` / `journey:<slug>` / `int:<slug>`.
- **Immutability:** never reuse or renumber IDs. Dropped features get `Status: dropped` (or `superseded by ...`); dropped tasks start Notes with `dropped`.

## 3. Templates

Files: `prd/prd.md`, `prd/sections/<CODE>.md`, `prd/data-model.md`, `prd/design-system.md`, `prd/decisions/ADR-<nnn>-<slug>.md`, `prd/assumptions.md`, `prd/index.json` (generated only, never hand-edited). `tests/acceptance/` and `tests/parity/` are protected.

**Root `prd/prd.md`:**
```markdown
---
id: PRD
title: <title>
reference: ["<reference URL>"]
captured: <YYYY-MM-DD>
parity_target: {structure: true, layout: true, interactions: true, brand: false, content: false}
milestones: [M0, M1, M2, M3]
---
# <title>
## Summary
<3-5 sentences: what, for whom, reference & capture date>
## Users and journeys
| Journey | Steps | Features |
## Scope
<In, out, later>
## NFR budgets
<LCP <=2.5s, CLS <=0.1, INP <=200ms (measure real interactions for full-lifecycle latency; TBT only tracks load-time main-thread blocking and is not a drop-in proxy); 0 critical/serious axe violations on wcag2a/aa/21a/21aa/22aa + manual review (axe catches ~57% in Deque's audit sample); SEO/security/browser matrix>
## Architecture
<stack, hosting, store, auth; link ADR-<nnn>>
## Milestones
| Milestone | Goal |
## Sections
| Code | Section | Milestone | Depends on | Covers | Purpose |
## Glossary
## Done definition
```

**Section `prd/sections/<CODE>.md`:**
```markdown
---
id: <CODE>
title: <title>
milestone: <M0-M3>
depends_on: [<CODE>]
reference_archetypes: [arch:<slug>]
---
# <CODE> <title>
<2-3 sentence purpose>

## <CODE>-<n> <feature title>
Story: As a <role>, I <action>, so that <outcome>.
Milestone: <M0-M3>
Depends on: <ids>
Evidence: arch:<slug>, int:<slug>, journey:<slug>

### Acceptance criteria
| ID | Criterion | Check |
| <CODE>-<n>.AC1 | Given <ctx>, when <act>, then <1 observable result>. | tests/acceptance/<area>/<name>.spec.ts |
### UI states / Data contract / Edge cases / Out of scope (omit if none)
### Tasks
| Task | Goal | Area | Depends on | Satisfies | Tests | Size | Notes |
```

## 4. Criteria, Tasks & Status Discipline

- **Acceptance criteria:** strict `Given <context>, when <action>, then <one observable result>` order; split multi-outcome `then` clauses. Check must be `tests/<path>` or `parity:` / `lighthouse:` / `axe:` / `bundle:` + name. Ban unmeasurable words ("fast", "intuitive", "correctly"). The three-criterion minimum is a scope warning, so a narrow amendment can use fewer without adding unrequested behavior.
- **Tasks:** 1-sentence Goal, 1 relative Area path, `S` or `M` size only, `Satisfies` only from own feature, `Depends on` same/earlier milestone only, **no implementation steps**. Carry feature dependencies to the tasks they affect. Check the proposed graph for cycles and forward edges. If a prerequisite is unsettled, leave its task unscheduled rather than moving an existing requirement to make the graph pass. First M0 task scaffolds a new repo and wires its required CI checks.
- **Status & protection:** never put delivery-progress words (`todo`, `in-progress`, `done`) or checkboxes in `prd/` (those belong in the tracker); immutable lifecycle markers (`Status: dropped`, `superseded by ...`) on retired IDs are the sole exception. Builders read `prd/` and never edit `prd/`, `tests/acceptance/`, or `tests/parity/` (enforced via CI path check).

## 5. Lint, Critics & Review Gates

Run stage rules cumulatively (`ERROR <id> <rule> <reason>` blocks; `WARN` does not):

| Stage | Rules |
|---|---|
| S2 | `frontmatter` (all fields + 9 root headings in order), `id-format`, `id-duplicate`, `depth` (no L4/`####`), `milestone-unknown`, `coverage` (>=0.95 discovery IDs covered) |
| S3 | `section-index`, `ac-count` (<=10; WARN <3), `ac-format`, `ac-check`, `story`, `evidence` (or `Evidence: none` + reason for `FND`), `assumption-format`, `dep-unresolved`, `dep-cycle`, `section-size` (WARN), `stale-index` (WARN) |
| S5 | `dep-forward-milestone`, `task-scope`, `task-fields`, `task-size` (`S`/`M`), `task-satisfies`, `task-count` (1–8; WARN 1), `ac-uncovered`, `check-uncovered` |

**5 Fresh Critics** (read files + discovery pack only): (1) **Completeness** (unmapped archetypes/journeys, missing UI states), (2) **Testability** (unobservable `then`, missing/vague checks), (3) **Consistency** (entity/field drift vs `data-model.md`), (4) **Feasibility & order** (forward deps, NFRs, missing test doubles), (5) **Scope** (gold plating, brand/content bleed, filler). Format: `| ID | Severity (high/medium/low) | What breaks | Evidence |`. Revise high/medium findings and rerun up to 3 rounds (or 2 rounds with no drop in `high`); log leftovers as `A-<nnn>` in `prd/assumptions.md`. Never waive lint errors.

**Review, Amendments & No-Reference Variant:** Owner reviews local PRD/tasks before implementation unless an explicit small end-to-end request waives it. Mid-build changes to `prd/` or protected tests must go through a dedicated spec-amendment PR reviewed separately from implementation diffs; changes touching overview or adding >10% features return to owner. Without a reference URL, S1 becomes sourced web research, set `reference: []` and all `parity_target` keys `false` (skipping evidence/coverage lint), and S4 writes journey tests from ACs.
