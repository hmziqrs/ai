---
name: z-project-init
description: >-
  Initialize, audit, or update one project's ZCode specialists and domain
  skills, with a source commit and per-file snapshot for drift detection.
  Global Core installation belongs to install.md.
---

# z-project-init

Manage one project's `.zcode/agents/`, `.agents/skills/`, and `.zcode/hmziqrs-ai-snapshot.json` from `hmziqrs/ai`. Keep Global Core global;
install only specialists and skills the target project needs.

## Scope and modes

Resolve the canonical target root (or requested monorepo workspace) and ensure project destinations never coincide with global stores. Reviewing
this skill does not authorize installing it into the current repo.
- **Initialize / add:** select matching artifacts and copy into target; preserve previously managed selections unless reconciliation/removal is
  requested.
- **Audit / check:** report drift, missing prerequisites, dependency gaps, and proposed changes; never copy, delete, install, clone, upgrade a
  snapshot, or write any files.
- **Update:** compare existing snapshot with disk before replacing managed files; preserve recorded selections and add newly required
  dependencies. A disappearing stack is a removal proposal, not permission to delete.

State target, mode, source revision, selections, and affected paths. Proceed under existing setup/update authorization (ask only on ambiguity or
conflict resolution; no routine approval gate). Never modify app code, manifests, project rules, target Git state, or other projects.

## Installation boundaries

| Content | Destination | Policy |
|---|---|---|
| Core agents: `general-pro`, `general-flash`, `explore-flash`, `workflow-launcher` | `~/.zcode/agents/` | Global-only; regular files |
| Harness skills: `z-workflow`, `z-project-init` | `~/.zcode/skills/` | Global-only; whole folders |
| Baseline: `antislop-copy`, `code-comments`, `test-quality-guardrails`, `test-quality-tdd-agents`, `test-quality-audit` | `~/.agents/skills/` | Global universal policies |
| Selected active `z-*` specialists | `<project>/.zcode/agents/` | Project-local; regular files |
| Selected category and external domain skills | `<project>/.agents/skills/` | Project-local; whole folders |

Never put harness/workflow skills in `.agents/skills/` or per project. Only observe active Global Core prerequisites and report missing ones;
never mutate globals unless Global Core setup via `install.md` was also requested. Preserve unrelated user-managed artifacts. An explicitly
requested self-contained checkout may copy baseline category skills locally (recorded as `domainSkills`), never core agents or harness skills.

**Restricted material:** never read, enumerate, search, hash, copy, or inspect `archive/` or retired material anywhere (only an explicitly
requested mechanical `git mv archive/… <active-path>` without reading is allowed). `research/` is outside discovery/install scope. Exclude both
before any traversal; bound operations to selected active folders and validated managed paths. Retired snapshot records block migration without
probing or silent dropping.

## Select artifacts from evidence

Inspect target manifests in each relevant workspace package (`Cargo.toml`, `src-tauri/Cargo.toml`, `tauri.conf.json`/`json5`/`Tauri.toml`, `package.json`,
`wrangler.toml`/`json`/`jsonc`, `cloudflare.config.ts`, `svelte.config.*`, `astro.config.*`, `nsh.json`, `pubspec.yaml`), using active source
only when manifests are insufficient (exclude vendor/generated/restricted dirs). Combine matching rows, deduplicate by identity, and explain
selections. Record which manifest path and dependency or config triggered each row. Resolve declared workspace dependencies through their
workspace root. Deduplicate artifacts across packages, and read selected agents' skill routing to resolve dependencies and compatible versions.

| Stack / task | Project agents (omit `.md`) | Domain skills and conditions |
|---|---|---|
| Rust crate | `z-rust-engineer`; `z-rust-async-engineer` (async); `z-unsafe-ffi-auditor` (unsafe/FFI) | External: `rust-best-practices`, `rust-testing`; `rust-async-patterns` (async) |
| Rust optimization / hot paths | `z-rust-perf-engineer`; memory/SIMD/async/unsafe specialists for that work | Bundled: `rust-superopt`, then `rust-simd-crates`, `rust-simd-kernels`, `rust-parallel-cache`, `rust-fast-architecture`, `rust-string-perf`, `rust-succinct-structures`, `rust-service-comms`, `rust-embedded-storage` as relevant |
| Ratatui | `z-rust-engineer`; async specialist when used | External: first version-compatible of `ratatui-tui-blacktop`, `ratatui-tui-pedronauck` (report if none); `tui-use` (runtime verification), `rust-best-practices`, `rust-testing` |
| GPUI (`gpui-kit`) | `z-gpui-engineer`, `z-rust-engineer`; `z-native-device-verifier` (live verification) | External: `gpui-kit`, `gpui-kit-design-guides`; async skills when used; `open-computer-use` (desktop verification). Bundled: `rust-i18n` (when localizing). Raw `gpui` selects this row (D8) |
| Native Shell (NSH) | `z-nsh-engineer`, `z-rust-engineer` (Rust crate), `z-rust-async-engineer` (async), `z-unsafe-ffi-auditor` (unsafe/FFI), `z-native-device-verifier` (live), `z-qa-evaluator` (web QA), `z-security-auditor` (credentials/third-party) | Bundled: `nsh-component-library`, `nsh-lists-performance`, `nsh-motion-gestures`, `nsh-forms-navigation`, `nsh-testing`, `nsh-host-embedding`, `nsh-signed-delivery`; `rust-i18n` (when localizing). External: `nsh`, `nsh-design-guides`, `rust-best-practices`, `rust-testing`; `rust-async-patterns` (async); `agent-browser` (web), `open-computer-use` (desktop), `mobilecli`/`mobile-automation` (mobile) per target |
| Tauri v2 | `z-tauri-integrator`, matching Rust/frontend specialists; `z-native-device-verifier` (native), `z-qa-evaluator` (browser QA) | External: `tauri-v2`, `tauri`, `understanding-tauri-architecture`, `calling-rust-from-tauri-frontend`, `configuring-tauri-permissions`, `integrating-tauri-js-frontends`, plus matching Rust/frontend skills; `agent-browser` (web), `open-computer-use` (desktop), `mobilecli`/`mobile-automation` (mobile) per target |
| Axum | `z-axum-engineer`, `z-rust-engineer`, `z-rust-async-engineer` | External: `axum-web-framework`, `axum-code-review`, `rust-async-patterns`, `rust-best-practices`, `rust-testing`. Bundled: `rust-service-comms` |
| Svelte / SvelteKit | `z-svelte-engineer`; `z-qa-evaluator` (web QA) | External: `svelte-code-writer`, `svelte-core-bestpractices`; `shadcn-svelte`, `TanStack Form` (when used), `agent-browser` as applicable. Bundled: `sveltekit-paraglide` (Paraglide i18n) |
| Astro | `z-astro-engineer`; `z-qa-evaluator` (web QA) | External: `astro`; `starwind-ui`, `seo-audit`, `programmatic-seo` when applicable. Bundled: `astro-i18n` (localization) |
| TanStack packages | `z-tanstack-engineer`; `z-qa-evaluator` (web QA) | External: only installed package/version/framework's matching skills per routing (never infer React/Router/Start from Query/Table alone; zero skills is valid for e.g. `@tanstack/svelte-query` — use official docs and say so) |
| Cloudflare runtime/bindings | `z-cloudflare-engineer` | External: `cloudflare`, `workers-best-practices`; `durable-objects`, `wrangler`, `cf-cli`, `workers-profiling`, `agents-sdk`, `drizzle-orm-d1` as applicable |
| ElysiaJS | `z-elysiajs-engineer` | External: `elysiajs`; `better-auth`, `drizzle-orm-d1` only when used |
| Next.js / React | `z-nextjs-engineer`; `z-qa-evaluator` (web QA) | External: `react-doctor`; `tailwind`, `better-auth`, `drizzle-orm-d1`, `agent-browser` when used |
| React Native / Expo | `z-react-native-engineer`; `z-native-device-verifier` (live) | External: `react-doctor`; `mobilecli`/`mobile-automation` (mobile verification); `tailwind` (NativeWind) |
| Hono | `z-hono-engineer`; `z-cloudflare-engineer` (Workers deploy) | External: only `cloudflare` and `workers-best-practices` when deployed on Workers; `better-auth`, `drizzle-orm-d1` only when used |
| Flutter | `z-flutter-engineer`; `z-native-device-verifier` (live) | External: task-matched `flutter-*`/`dart-*`; `mobilecli`/`mobile-automation` (mobile), `open-computer-use` (desktop). Bundled: `flutter-slang` (slang i18n) |
| Security review requested/required | `z-security-auditor` | Task-matched dependencies only |
| PRD / site-recon / parity testing | Stack specialists; `z-qa-evaluator` (web QA) | Bundled: requested `prd-authoring`, `site-recon`, `parity-testing`; External: `agent-browser` (with `site-recon`) |
| Consumer-facing Website Spec audit | `z-web-spec-auditor` | Bundled: `web-spec-audit`; external browser/SEO skills only for requested checks |

**Deterministic selection rules (binding):**
- **D1 Conditional evidence:** "task-matched", "when used", "as applicable/relevant", and "for/when/only when X" require the matching manifest
  dep/config (or code import/config if manifests are insufficient) OR the user's declared task naming X at run start. Framework presence alone
  never satisfies a conditional.
- **D2 Zero-match outcome:** If no row matches and no snapshot exists, install nothing and write no snapshot (still name uncovered stacks in the
  report). A user-requested reconciliation emptying an existing snapshot rewrites it to empty via Step 4. If at least one row matches alongside
  uncovered stacks, write `coverageGaps` (omit when empty). Empty plans skip Step 4 except reconciliation rewrites.
- **D3 Precedence:** Matrix rows are the selection authority; agent routing only resolves deps for selected agents. Unconditional routing entries
  not selected by the matrix are reported as divergences (never silently installed/dropped), except Global-Core baseline skills (D7). Audits
  apply the exact same rule.
- **D4 `detectedStacks` vocabulary:** One lowercase-hyphen key per matched row: `rust`, `rust-optimization`, `ratatui`, `gpui`, `tauri`, `axum`,
  `svelte`, `astro`, `tanstack`, `cloudflare`, `elysiajs`, `flutter`, `security-review`, `product-workflow`, `web-spec`, `nextjs`,
  `react-native`, `hono`, `nsh`. Unmatched manifests go in the report (and `coverageGaps` if another row matched): `node-typescript` (with
  `tsconfig.json`) / `node-javascript` (`package.json`), `go` (`go.mod`), `python` (`pyproject.toml`). A matched stack's toolchain language or
  importing code is in-scope, never a gap; record gaps only for separately manifested uncovered surfaces.
- **D5 Empty-selection `sourceDirty`:** Empty selection sets `sourceDirty: false` vacuously with no git command run.
- **D6 Local-store provenance:** Managed externals copied from the local store record `sourceUrl` as `file://...` and omit `sourceRevision`.
- **D7 Baseline exclusion:** The 5 Global-Core baseline skills never enter `externalSkillDependencies`; they live in `globalCore.baselineSkills`
  and are observe-only (unless explicitly copied for a self-contained checkout as `domainSkills`).
- **D8 GPUI is gpui-kit-canonical:** `gpui-kit` is the canonical dependency shape; raw `gpui` still selects the GPUI row and same skills.

Discover bundled `SKILL.md` folders from active category metadata in `AGENTS.md` (not root walks), excluding `harness/`, `research/`, `archive/`.
Verify folder/frontmatter name equality and uniqueness; never substitute retired artifacts.

## Execution

### 1. Resolve an active source and revision
Use the user's `hmziqrs/ai` path or current workspace if it is that repo; otherwise in mutating modes clone `https://github.com/hmziqrs/ai.git`
(`--no-checkout`) and materialize only permitted active paths (never restricted dirs). Never switch/reset a user's checkout; use a separate
restricted checkout if a different revision is needed. Initialize/add with an existing snapshot defaults to its recorded commit; update and fresh
init default to HEAD. Audit defaults to the snapshot's recorded commit (or requested revision/HEAD for upgrade previews) without cloning; if no
permitted source or matching commit is available, compare disk to snapshot hashes and report source checks unavailable. Verify the source
identity (requested known checkout or canonical upstream), then use `git -C <aiRepo> rev-parse <selected-revision>^{commit}` and its short form.
For working-copy sources compute `sourceDirty` from `git -C <aiRepo> status --porcelain --untracked-files=all -- <selected-active-source-paths>`
(skip on empty selection per D5). Keep exact source bytes or digests for planning, and recheck them before copying.

### 2. Read the snapshot and build a file-level change plan
Read [references/snapshot.md](references/snapshot.md). Validate schema, paths, and absence of restricted/retired paths before accessing targets
(block and report on unknown schemas/unsafe paths). Compare **recorded digest, destination digest, and desired source digest** for each
affected active file, including references, scripts, and assets:

| Evidence | Disposition |
|---|---|
| Managed destination matches its baseline | No-op if desired bytes match. Otherwise plan the authorized replacement or removal. |
| Managed destination differs from its baseline, or is missing | Preserve the local edit or deletion. Record the conflict and original baseline. |
| Destination exists with no baseline | Preserve it as unowned. An identical file is eligible for explicit adoption without copying. |
| Destination and baseline are both absent | Plan a regular-file copy if selected and authorized. |

Retain prior selections unless removal is requested. Reconcile obsolete active managed files only where their ownership and digest match. Include
Step 3 in the plan. Without overwrite or adoption authorization, retaining the affected paths is the default resolution. Continue with independently
authorized changes whose dependencies and source provenance are verified. For example, a clean managed file can be updated while another file
keeps a local edit if the retained file's recorded baseline matches its bytes at the target source revision. If the target source also changed
the retained file, defer the bundled revision update when a single-source snapshot would misstate provenance. Report which writes can proceed and
which are blocked. In a plan-only request, state expected effects and assumptions without applying them.

### 3. Resolve external dependencies
Check agent routing + available-skills index, verifying actual files and versions on disk. If an artifact's declared version scope sits outside
the project's range: install if it is the sole candidate, recording observed version vs declared scope in `reason` and warning (never
block/silent); if multiple candidates share the name, prefer version-compatible ones by precedence (permitted existing source, then agent-named
upstream), or apply precedence + record-and-warn if none are compatible (ask if tied). Verify the identity and provenance of an observed
same-name dependency before counting it as installed. Plan required copies to `<project>/.agents/skills/` as regular files under canonical
names. Preserve user-managed copies and record D6 `file://` provenance for copies from the local store. Execute approved copies in Step 4.
Scan selected source `SKILL.md`s for relative sibling refs (`../<name>/…`) on every run; record unresolvable ones as
`missing` with `reason` (treat "when available" refs and D7 baseline skills as observations only). Name collisions with bundled skills require
user choice recorded as `name-collision`. Never run CLIs, remote installers, or mutate globals; report missing/blocked deps via `readiness`.

### 4. Copy and publish the verified snapshot
Skip on empty plan (except D2 reconciliation rewrite). Stage outside destination folders; reject symlinked sources or symlinked destination
ancestors; keep regular copies within target root, preserving executable modes without nesting folders. Recheck affected disk baselines before
mutation, verify final bytes/inventories, then atomically replace `.zcode/hmziqrs-ai-snapshot.json` last (single `sourceCommit` for all bundled
artifacts; on failure preserve prior manifest and report partial paths). Advance `sourceCommit` only when retained bundled baselines and
verified copies are consistent with that revision. For an applied subset, record verified new digests, retain the original digest for local
drift, and omit unadopted destinations from managed inventory. Record conflicts as `{path, state, resolution}`. Keep `inventoryComplete` false
until the full inventory verifies and set `readiness` from required dependency outcomes. A proposed operation does not change installed metadata.

### 5. Verify and report
Verify bytes, regular-file types, and executable modes for applied copies. Confirm preserved paths and out-of-scope installations were unchanged,
and record any retained digest mismatch as drift. Check external statuses, `readiness`, and `inventoryComplete`. A repeated no-op leaves the
snapshot and `installedAt` untouched. Report mode, target, source commit/dirty status, changed artifacts, `conflicts`, blocked migrations,
dependency gaps, and uncovered stacks
(`coverageGaps`). Audits report findings/plan only. After mutating runs, state: **ZCode loads agents at session start — restart ZCode or open a
new session in `<project>`.** Never launch a workflow or claim runtime verification.
