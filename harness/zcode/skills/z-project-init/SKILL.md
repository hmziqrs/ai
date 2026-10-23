---
name: z-project-init
description: >-
  Initialize, audit, or update one project's ZCode specialists and domain
  skills, with a source commit and per-file snapshot for drift detection.
  Use for project-local ZCode setup, stack-specific additions, and isolated
  project updates. Global Core installation belongs to install.md.
---

# z-project-init

Manage one project's `.zcode/agents/`, `.agents/skills/`, and
`.zcode/hmziqrs-ai-snapshot.json` from `hmziqrs/ai`. Keep Global Core global
and install only specialists and skills the target project needs.

## Scope and modes

Resolve the target project root from the user's path or current project;
in a monorepo, use the requested workspace boundary. Resolve its canonical
path and ensure project destinations cannot coincide with global stores.
A request to review this skill itself does not authorize installing it into
the current repo.

- **Initialize / add:** select matching artifacts and copy them into the
  target. Preserve previously managed selections unless the user asks to
  reconcile or remove them.
- **Audit / check:** report drift, missing prerequisites, dependency gaps,
  and the proposed changes. Do not copy, delete, install dependencies,
  clone repositories, upgrade a snapshot, or write any project/global files.
- **Update:** compare the existing snapshot with disk before replacing
  managed files. Preserve the recorded selections and add newly required
  dependencies. A stack disappearing is a removal proposal, not permission
  to delete that stack's files.

State the target, mode, source revision, selections, and affected paths.
Proceed under the user's existing setup/update authorization. Ask only
when the target is ambiguous or an affected file needs a decision; do not
add a routine plan-approval gate. Do not change application code, manifests,
project rules, the target's Git state, or any other project's installation.

## Installation boundaries

| Content | Destination | Policy |
|---|---|---|
| Core agents: `general-pro`, `general-flash`, `explore-flash`, `workflow-launcher` | `~/.zcode/agents/` | Global-only; regular files |
| Harness skills: `z-workflow`, `z-project-init` | `~/.zcode/skills/` | Global-only; whole folders |
| Baseline: `antislop-copy`, `code-comments`, `test-quality-guardrails`, `test-quality-tdd-agents`, `test-quality-audit` | `~/.agents/skills/` | Global universal policies |
| Selected active `z-*` specialists | `<project>/.zcode/agents/` | Project-local; regular files |
| Selected category and external domain skills | `<project>/.agents/skills/` | Project-local; whole folders |

Never put harness skills in `.agents/skills/` or install workflow skills
per project. Check only the named active Global Core prerequisites and
report missing ones. Do not repair, update, or clean global directories as
part of project setup; use the source repo's `install.md` only when the
user also requested Global Core installation/update. Preserve unrelated
user-managed agents and skills. An explicitly requested self-contained
checkout may include local copies of baseline category skills; record them
as domain skills, never copy the core agents or harness skills locally.

**Restricted material:** never read, enumerate, search, hash, copy, or
otherwise inspect `archive/` or legacy/retired material anywhere. The only
permitted interaction is an explicitly requested mechanical
`git mv archive/… <active-path>` restoration, without reading first.
`research/` is outside this skill's installation and discovery scope.
Exclude both directories before recursive discovery, including in target
projects and external sources. Bound operations to selected active source
folders and validated managed paths; do not scan entire `.zcode/` trees
for old installs. If existing snapshot metadata references retired
artifacts, report a blocked migration without probing those paths or
silently dropping their records. Installation is not authorization to
inspect or remove retired material.

## Select artifacts from evidence

Inspect manifests and workspace members within the target boundary:
`Cargo.toml` (including workspace dependencies and dependency aliases),
`src-tauri/Cargo.toml`, `tauri.conf.json` / `tauri.conf.json5` /
`Tauri.toml`, `package.json`, `wrangler.toml` / `wrangler.json` /
`wrangler.jsonc`, `cloudflare.config.ts`, `svelte.config.*`,
`astro.config.*`, and `pubspec.yaml`. Use relevant active source only when
manifests are insufficient. Exclude generated/vendor directories and
restricted material. A filename, generic `agents` package, or benchmark
directory alone does not establish every related stack.

Combine matching rows, deduplicate by artifact identity, and explain the
selection. Explicit user requests can select a profile before its scaffold
exists. Conditional additions require the corresponding feature or task;
framework presence alone does not require i18n, SIMD, performance campaigns,
or both desktop and mobile tooling. Read the selected active agent's skill
routing to resolve required dependencies and compatible versions.

| Stack / task | Project agents (names omit `.md`) | Domain skills and conditions |
|---|---|---|
| Rust crate | `z-rust-engineer`; `z-rust-async-engineer` for async; `z-unsafe-ffi-auditor` for unsafe/FFI | External: `rust-best-practices`, `rust-testing`; `rust-async-patterns` for async |
| Rust optimization requested or demonstrated hot paths | `z-rust-perf-engineer`; memory, SIMD, async, or unsafe specialists only for that work | Bundled: `rust-superopt`, then `rust-simd-crates`, `rust-simd-kernels`, `rust-parallel-cache`, `rust-fast-architecture` as relevant. External: `rust-string-perf`, `rust-succinct-structures`, `rust-service-comms`, `rust-embedded-storage` as relevant |
| Ratatui | `z-rust-engineer`; async specialist when used | External: a version-compatible `ratatui-tui-blacktop` or `ratatui-tui-pedronauck`; `tui-use` for runtime verification, plus Rust requirements |
| GPUI / GPUI Kit | `z-gpui-engineer`, `z-rust-engineer`; `z-native-device-verifier` for live verification | External: `gpui-kit`, `gpui-kit-design-guides`; async skills when used; `open-computer-use` for desktop verification. Bundled: `rust-i18n` when localizing with that crate |
| Tauri v2 | `z-tauri-integrator`, matching Rust/frontend specialists; `z-native-device-verifier` for native verification, `z-qa-evaluator` for browser QA | External: `tauri-v2`, `tauri`, `understanding-tauri-architecture`, `calling-rust-from-tauri-frontend`, `configuring-tauri-permissions`, `integrating-tauri-js-frontends`, plus matching Rust/frontend skills. Verification tooling only for selected targets: `agent-browser` (web), `open-computer-use` (desktop), `mobilecli` / `mobile-automation` (mobile) |
| Axum | `z-axum-engineer`, `z-rust-engineer`, `z-rust-async-engineer` | External: `axum-web-framework`, `axum-code-review`, `rust-service-comms`, `rust-async-patterns`, Rust requirements |
| Svelte / SvelteKit | `z-svelte-engineer`; `z-qa-evaluator` for web QA | External: `svelte-code-writer`, `svelte-core-bestpractices`; `shadcn-svelte`, Svelte-compatible TanStack Form guidance, `agent-browser` as applicable. Bundled: `sveltekit-paraglide` for Paraglide/SvelteKit localization |
| Astro | `z-astro-engineer`; `z-qa-evaluator` for web QA | External: `astro`; `starwind-ui`, `seo-audit`, `programmatic-seo` when applicable. Bundled: `astro-i18n` for localization |
| TanStack packages | `z-tanstack-engineer` | External: only the installed package/version/framework's matching skills, per the agent's routing; do not infer React, Router, or Start from Query/Table alone |
| Cloudflare runtime/bindings | `z-cloudflare-engineer` | External: `cloudflare`, `workers-best-practices`; `durable-objects`, `wrangler`, `cf-cli`, `workers-profiling`, `agents-sdk`, `drizzle-orm-d1` as applicable |
| ElysiaJS | `z-elysiajs-engineer` | External: `elysiajs`; `better-auth`, `drizzle-orm-d1` only when used |
| Flutter | `z-flutter-engineer`; `z-native-device-verifier` for live verification | External: task-matched `flutter-*` / `dart-*` skills; `mobilecli` / `mobile-automation` for mobile verification. Bundled: `flutter-slang` when using slang localization |
| Security review requested or required by project | `z-security-auditor` | Its task-matched dependencies; do not make every project install an unrelated specialist |
| PRD / reference-site recon / parity testing requested | Stack specialists; `z-qa-evaluator` for web QA | Bundled: only the requested `prd-authoring`, `site-recon`, `parity-testing` capabilities |
| Consumer-facing Website Specification audit requested | `z-web-spec-auditor` | Bundled: `specification-website`, `web-spec-audit`; external browser/SEO skills only for the requested checks |

Bundled skills live in active top-level category directories (for example
`languages/rust/`, `i18n/`, `product/`, `testing/`, `web-spec/`, `copy/`,
and `coding/`). Discover active `SKILL.md` folders in these categories and
new categories, including nested groups, excluding `harness/`, `research/`,
`archive/`, and known retired material before traversal. No category
registration is required; install flat by folder name. Check that bundled
folder and frontmatter names agree and are unique. If the required active artifact is
absent, report it; never substitute a similarly named retired artifact.

## Execution

### 1. Resolve an active source and revision

Use the user's `hmziqrs/ai` path or the current workspace if it is that
repo. Otherwise, in a mutating mode, clone
`https://github.com/hmziqrs/ai.git` without checkout and materialize only
permitted active paths; never check out restricted directories or retired
material. Do not reset or switch a user's source checkout. If the desired
revision differs from its HEAD, use a separate source checkout restricted
the same way, even when that commit is already available locally.

Use the requested revision. Initialize/add with an existing snapshot
defaults to its recorded commit; update defaults to the resolved source
checkout's HEAD. Fresh initialization uses that HEAD. Audit defaults to
the snapshot's recorded commit for provenance comparison; if the user asks
for an upgrade preview, compare the requested revision or available HEAD.
Audit may read a permitted existing source but cannot create a checkout.
Without one, compare disk to snapshot and report source checks unavailable.

Once the source directory is at the chosen revision, record
`git -C <aiRepo> rev-parse HEAD` and
`git -C <aiRepo> rev-parse --short=7 HEAD`. Determine `sourceDirty` only
over selected active source paths, with
`git -C <aiRepo> status --porcelain -- <selected-active-source-paths>`;
never run unrestricted status/discovery over the source tree. A dirty
source is commit-plus-recorded-file-hashes, not an exact clean commit pin.
Report that distinction. Verify the selected source does not change while
staging and copying; restart comparison if it does.

### 2. Read the snapshot and build a file-level change plan

Read [references/snapshot.md](references/snapshot.md) for the schema,
path validation, complete inventories, external dependency ownership, and
migration rules. Validate metadata before following any recorded path.
Unknown schemas, unsafe paths, or references to restricted material block
mutation; report them without probing their targets.

For each selected active artifact, compare **old snapshot, current disk,
and desired source**. Check every owned file, including skill references,
scripts, and assets. Report missing, modified, added, removed, and unchanged
files separately. Limit target inventory to selected active skill folders;
exclude restricted material before descent. Preserve unrelated artifacts.

- Replace or remove an owned file automatically only when disk still
  matches its recorded baseline and that action is in the requested scope.
- An affected locally modified file, user-added file, untracked destination
  collision, or locally deleted managed file needs an explicit resolution
  before overwrite, deletion, or restoration. If disk already equals the
  desired source, it needs no overwrite; adopting it into management must
  be included in the stated plan.
- For an existing installation without a usable snapshot, do not assume
  ownership. Present adoption/replacement choices for collisions.
- Remove obsolete **active managed files** when the source removes them;
  never recursively delete a destination folder or delete untracked files.
  Retired/restricted material stays outside this procedure.
- Retain previously managed selections by default. Removing a whole active
  artifact requires a requested reconciliation/removal; validate drift
  first. Do not silently repin unchanged selections from another commit.

Include external dependency checks from Step 3 in the plan. Resolve all
affected conflicts before changing any managed files, including dependency
files. Audit continues through those read-only checks and skips Step 4.

### 3. Resolve external dependencies

Use the selected agents' routing and the session's available-skills index.
Verify actual files and applicable versions; an index label alone is not
proof of installation. Prefer a permitted existing source or the upstream
source named by that agent. In audit mode, report dependency availability,
compatibility, scope, and ownership without installing anything; finish
with the proposed plan and Step 5's read-only verification/report.

In a mutating mode, plan copies of required compatible skill folders
into `<project>/.agents/skills/`, as real files, when covered by the user's
setup request. Preserve user-managed copies; never silently claim them as
owned or overwrite them. Record source/revision when available. Stage and
copy dependencies together with bundled artifacts in Step 4, after all
affected conflicts are resolved.

An existing global skill is a session dependency, not a project-local
installation. Report missing, globally available, incompatible, or
policy-blocked dependencies honestly; do not claim the project is
self-contained until required local copies exist. Do not install a CLI,
run a remote installer, change global skill stores, or bypass a source
allowlist to resolve a missing skill. Missing dependencies block only the
affected readiness claims; report partial setup if others can be installed.

### 4. Copy and publish the verified snapshot

Stage the approved desired files outside the destination folders. Reject
symlinked source artifacts and symlinked destination ancestors rather than
following them; regular copies must stay within the target root. Create
only required project-local directories. Copy complete selected skill
folders, preserving executable modes, without nesting a second copy on
reruns. Reconcile using the approved file plan so removed source files do
not linger and user-added files survive. Never copy global core agents or
harness skills into the project.

Recheck affected disk baselines immediately before mutation. Verify final
bytes and inventories against the staged source, then write the snapshot
to a sibling temporary file and atomically replace the old manifest last.
Use one source revision for all bundled artifacts; do not publish a mixed
revision snapshot. On failure preserve the previous manifest, report any
partially changed paths, and do not report success or silently accept those
paths as a fresh baseline.

### 5. Verify and report

- Each managed agent is a regular file at its recorded project-local path.
- Every managed skill file exists and hashes correctly, including support
  files; the managed inventory matches the selected source inventory.
- This run installed no core agents or harness skills per project, and
  changed no globals or unrelated project files. Check named active paths,
  not unrestricted directory scans for retired artifacts.
- External dependency statuses match observed scope and ownership. Report
  unresolved requirements and any incomplete snapshot coverage.
- A repeated run with the same source and selections proposes no content
  changes; leave the snapshot and its timestamp unchanged on a no-op.

Report mode, target, source commit and dirty status, installed/updated/removed
active artifacts, preserved conflicts, blocked migrations, and dependency
gaps. Audit reports findings and a plan only. After a mutating run, state:
**ZCode loads agents at session start — restart ZCode or open a new session
in `<project>`.** Do not launch a workflow or claim runtime verification as
part of setup.
