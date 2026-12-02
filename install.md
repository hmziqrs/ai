# Installing `ai`

There is no installer script. This file is the procedure: an AI agent
given this repo completes it with its own file tools, and a human can
follow the same steps. Everything is plain copies — no build, no
dependencies.

Installable content comes in two kinds (see [README.md](README.md)):

- `harness/zcode/` — the ZCode kit (agents and ZCode-specific skills).
- other top-level directories except `research/` and `archive/`
  (`copy/`, `coding/`, …) are cross-harness skill categories. **All
  categories apply to every harness.**

`research/` contains source reports and historical snapshots; `archive/`
contains the retired pre-2026-10 workflow family and all other legacy
material. Exclude both from all discovery and copy operations. **Never
read anything under `archive/` — absolute, no exceptions**; the only
permitted interaction is a mechanical, user-requested `git mv`
restoration (move without reading; see AGENTS.md). Installation does not
authorize reading `research/` either — follow the access rule in
[AGENTS.md](AGENTS.md).

## Installation policy: Global Core vs Per-Project Niche (hard rule)

Do **not** dump all agents or all domain skills into global `~/.zcode/` or
`~/.agents/skills/` directories. Global installs pollute every session's
index across unrelated repositories and force every project on the machine
to update simultaneously whenever `hmziqrs/ai` changes.

| Tier | Destination | What belongs here |
|---|---|---|
| **1. Global Core (machine-wide)** | `~/.zcode/agents/`, `~/.zcode/skills/`, `~/.agents/skills/` | **Only the 4 core agents** (`general-pro.md`, `general-flash.md`, `explore-flash.md`, `workflow-launcher.md`), **the 2 core ZCode skills** (`z-workflow`, `z-project-init`), and **the 5 universal baseline skills** (`antislop-copy`, `code-comments`, `test-quality-guardrails`, `test-quality-tdd-agents`, `test-quality-audit`). |
| **2. Per-Project Niche (project-scoped via `z-project-init`)** | `<project>/.zcode/agents/`, `<project>/.agents/skills/`, `<project>/.zcode/hmziqrs-ai-snapshot.json` | **Only the niche `z-*.md` specialists** the project actually uses (for example `z-security-auditor`, `z-rust-engineer`, `z-qa-evaluator`) and **stack-specific domain skills** (`languages/rust/rust-*`, `product/*`, `testing/*`, and external framework skills), pinned by commit SHA and file hashes in the snapshot. |

Never install `general-pro`, `general-flash`, `explore-flash`, or
`workflow-launcher` per-project. Never install `z-*.md` specialists
globally.

## Step 1 — Global Core install

1. Copy **only the 4 global core agents** from `harness/zcode/agents/` to
   `~/.zcode/agents/`:
   - `general-pro.md`
   - `general-flash.md`
   - `explore-flash.md`
   - `workflow-launcher.md`
   Copy as regular files, never symlinks — ZCode silently skips symlinked
   agent files. Do **not** copy `z-*.md` into `~/.zcode/agents/`.
2. Copy **only the 2 global core ZCode skills** from
   `harness/zcode/skills/` to `~/.zcode/skills/` (whole folders, keeping
   folder names):
   - `z-workflow/` — the parallel fast-execution workflow skill
   - `z-project-init/` — the per-project initializer and snapshot manager
   Never copy ZCode-harness skills into `~/.agents/skills/`.
3. Copy **only the 5 universal baseline category skills** to
   `~/.agents/skills/` (whole folders, keeping folder names):
   - `copy/antislop-copy/`
   - `coding/code-comments/`
   - `coding/test-quality-guardrails/`
   - `coding/test-quality-tdd-agents/`
   - `coding/test-quality-audit/`
4. Update Global Core = compare and re-copy only the active folders/files
   above. Preserve local modifications and unrelated user-managed content.
   A project-only `z-project-init` run checks these prerequisites but never
   changes global installations unless the user also requests that work.

### Retired installations and the access rule

The previous workflow family is retired. The hard rule in
[AGENTS.md](AGENTS.md) applies to retired copies anywhere, including global
and project installations: do not enumerate, inspect, hash, or delete them
as part of installation/update. Do not scan directories to discover them.
If permitted snapshot metadata already references retired artifacts,
report that migration is blocked and preserve the snapshot. Do not claim
cleanup occurred. The only permitted interaction with archived content is
an explicitly requested mechanical `git mv` restoration, without reading
first; ordinary install/update authorization does not grant that action.

## Step 2 — Per-Project Niche install (`z-project-init` + snapshot manifest)

When initializing or updating a specific project `<project>`, load and
follow [`harness/zcode/skills/z-project-init/SKILL.md`](harness/zcode/skills/z-project-init/SKILL.md):

1. **Inspect `<project>`'s manifests** (`Cargo.toml`,
   `src-tauri/tauri.conf.json`, `package.json`, `wrangler.*`,
   `svelte.config.*`, `astro.config.*`, `pubspec.yaml`) and select only the
   matching niche artifacts from the `z-project-init` stack matrix.
2. **Copy selected niche sub-agents** (`harness/zcode/agents/z-*.md`) as
   regular files into `<project>/.zcode/agents/`.
3. **Copy selected niche domain skills** (for example
   `languages/rust/rust-*`, and for PRD / site-recon / parity work
   `product/prd-authoring`, `product/site-recon`,
   `testing/parity-testing`) into `<project>/.agents/skills/`.
4. **Write `<project>/.zcode/hmziqrs-ai-snapshot.json`** only after
   successful copy/verification, recording `sourceRepo: "hmziqrs/ai"`,
   `sourceCommit`, `sourceDirty`, `detectedStacks`, and
   `installed.{agents,domainSkills,externalSkillDependencies}`. Record a
   separate `sha256` entry for **every copied file**, including references,
   scripts, and assets. Keep external provenance and ownership separate
   from the bundled repo's commit. See the skill's
   [snapshot contract](harness/zcode/skills/z-project-init/references/snapshot.md).
5. **Updating one project:** compare snapshot, disk, and selected source
   before copying. Resolve affected local edits, local deletions, and
   untracked collisions first; preserve unrelated files. Reconcile obsolete
   active managed files without recursive destination deletion. Restricted
   or retired artifacts block migration rather than being inspected or
   removed. Publish the new snapshot last, without changing globals or
   another project.
6. **Audit/check only:** report the same comparisons and proposed plan
   without copying files, installing dependencies, or changing the snapshot.

## Skills-only installation

The same Global Core / Per-Project Niche split applies when installing only
skills. Copy the five baseline category folders globally and selected
active domain folders per project, following the paths above. Do not run
an unscoped whole-repo skill installer: discovery must exclude restricted
material before traversal, and harness skills have a different destination.

## Verify (ZCode)

Use explicit active paths and the validated snapshot, not unrestricted
`ls`/`find` over installations that may contain retired material.

- **Global Core:** verify the 4 named core agent files are regular files,
  the 2 named harness skill folders are under `~/.zcode/skills/`, and the
  5 baseline category folders are under `~/.agents/skills/`. Preserve
  unrelated content; do not claim absence of retired installs from these
  scoped checks.
- **Per-Project Niche:** verify all managed agents and every skill support
  file against the snapshot, including managed external dependencies.
  Confirm this run installed no core agents or harness skills per project,
  used real files, and changed no global installations. Report missing
  dependencies or incomplete ownership coverage instead of declaring full
  readiness.
- **No-op:** rerunning with identical source and selections produces no
  content changes and leaves the snapshot timestamp unchanged.
- Agents load at session start: restart ZCode or open a new session, then
  Settings → Subagents lists the copied agents.

## Specialist knowledge

Agent files name primary and task-specific skills. The category packs in
this repository supply comment/test discipline and Rust performance
knowledge. Framework skills, Rust practices/testing/async skills and
device tooling are separate dependencies. Resolve them from the session's
available-skills index before dispatch, and install missing requirements
from approved sources. Do not copy another machine's absolute paths into
personas or treat an absent required skill as available.

`z-gpui-engineer` references `gpui-kit` (`references/conventions.md`,
`references/coding-guides.md`, `references/recipes.md`, and
`references/gpui/*.md`) and requires `gpui-kit-design-guides`
(`references/design-guides.md`) for any visible screen, layout, spacing,
token, overlay, or interaction change, with documented fallback to the
official `https://gpui-kit.com/docs/*.md` pages when permitted by project
policy.

`z-tauri-integrator` references `tauri-v2`, `tauri`,
`understanding-tauri-architecture`,
`calling-rust-from-tauri-frontend`, `configuring-tauri-permissions`, and
`integrating-tauri-js-frontends`, separating Rust Core (`src-tauri/`),
capability/permission boundaries, and static frontend skills.

The Rust specialists (`z-rust-engineer`, `z-rust-perf-engineer`,
`z-rust-memory-engineer`, `z-rust-simd-engineer`, `z-rust-async-engineer`,
`z-unsafe-ffi-auditor`, `z-axum-engineer`) route across this repository's
nine `languages/rust/*` packs (`rust-superopt`, `rust-simd-crates`,
`rust-simd-kernels`, `rust-parallel-cache`, `rust-fast-architecture`,
`rust-string-perf`, `rust-succinct-structures`, `rust-service-comms`,
`rust-embedded-storage`) and the session-installed Rust skills
(`rust-best-practices`, `rust-async-patterns`, `rust-testing`,
`axum-web-framework`, `axum-code-review`).

`z-cloudflare-engineer` references [Cloudflare-maintained
skills](https://github.com/cloudflare/skills) directly, using installed
copies or official source URLs. `z-tanstack-engineer` references existing
per-package TanStack skills directly. Resolve only relevant dependencies
before dispatch.

`z-nsh-engineer` references the upstream `nsh` and `nsh-design-guides`
skills from `longbridge/nsh` and this repository's seven `coding/nsh/nsh-*`
skills. The upstream skills follow that repository's `main`, so they can
describe APIs a released CLI lacks.

`z-nextjs-engineer` is the Next.js/React specialist; framework guidance
comes from the official versioned Next.js/React docs (no packaged skill
exists for these stacks), routing to `react-doctor`; `tailwind`,
`better-auth`, `drizzle-orm-d1`, and `agent-browser` only when used.
`z-react-native-engineer` is the React Native/Expo specialist, drawing
on the official React Native/Expo docs, routing to `tailwind` when the
project uses NativeWind, with live device verification
through the `z-native-device-verifier` agent using `mobilecli` /
`mobile-automation`. `z-hono-engineer` is the Hono specialist across
Bun/Node/Deno/Cloudflare Workers, drawing on the official Hono docs;
Workers deployments route to `z-cloudflare-engineer` plus the
Cloudflare-maintained skills, with `better-auth` / `drizzle-orm-d1` only
when used.

## Report back

State the mode, source commit and dirty status, agents and skills installed
or updated, unresolved dependencies or blocked migrations, and that a
restart / new session is required to load newly copied agents.
