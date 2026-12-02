# ai: ZCode harness kit and cross-harness skills

The ZCode kit lives under `harness/zcode/`. Other top-level directories
except `research/` and `archive/` are cross-harness skill categories. There
is no installer: an AI agent pointed at this repo installs it from
[install.md](install.md); `llms.txt` is the agent entry point.

`research/` holds source reports and historical material. `archive/` holds
the retired pre-2026-10 workflow family. Both are excluded from
installation. Agents may read either only on an explicit user request or
during maintenance of that material, as required by [AGENTS.md](AGENTS.md).

```
ai/
├── harness/              harness-SPECIFIC kits
│   └── zcode/            ZCode kit: agents/, skills/, scripts/
├── copy/                 cross-harness skill category: writing & copywriting
│   └── antislop-copy/
├── coding/               cross-harness skill category: implementation & code discipline
│   ├── code-comments/
│   ├── test-quality-*/   the 3 test-quality skills, listed below
│   └── nsh/              Native Shell (nsh.dev) skills, the 7 nsh-* skills listed below
├── languages/            cross-harness skill category: language ecosystems
│   ├── rust/             Rust performance (the 9 rust-* skills) and rust-i18n
│   ├── dart/             flutter-slang
│   └── typescript/       sveltekit-paraglide, astro-i18n
├── product/              cross-harness skill category: product definition
│   ├── prd-authoring/
│   └── site-recon/
├── testing/              cross-harness skill category: verification
│   └── parity-testing/
├── web-spec/             cross-harness skill category: web specification
├── research/             source reports, design studies, and historical experiments (restricted)
├── archive/              retired workflow family: skills/, agents/, saved-workflows/, scripts/ (restricted)
└── install.md            the install procedure
```

## ZCode kit (`harness/zcode/`)

### Agents (`harness/zcode/agents/`)

| Agent | Model pinned | Role |
|---|---|---|
| `general-flash` | glm-5.3-flash | Full-tools general agent for objectively checkable work (CRUD, boilerplate, mechanical verification) |
| `explore-flash` | glm-5.3-flash | Read-only search + read-only code audits (reports findings, no verdict authority) |
| `general-pro` | glm-5.3 | Full-tools general agent for judgment-heavy work (complex implementation, audit verdicts, continue/stop decisions) |
| `workflow-launcher` | glm-5.3-flash (HIGH thinking) | Full-access launcher for `z-workflow` — does everything pre-workflow (explores, bootstraps an uninitialized project, parses optional phases and round budgets from the brief, plans every area), then writes one fresh dynamic-workflows script where each area runs its own phase chain with zero global barriers, and launches it |

These four core agents are the default global set in `~/.zcode/agents/`.
The reusable `z-*` domain and verification specialists install **per
project** into `<project>/.zcode/agents/` via `z-project-init` and are
tracked in `<project>/.zcode/hmziqrs-ai-snapshot.json`. Agent descriptions
select expertise; the coordinator assigns scope and explicit analysis,
implementation, or review authority.

### Skills (`harness/zcode/skills/`)

- **`z-workflow`** (global core): the only workflow skill — parallel by
  default with zero global phase barriers. The coordinator dispatches one
  `workflow-launcher` agent with the user's brief; the launcher does
  everything pre-workflow (including bootstrapping an uninitialized
  project) and launches one fresh script on the bundled `dynamic-workflows`
  contract in which every task is its own area running its own chain —
  implement → optional audit → optional test → … — inside its own fan-out
  callback, so an area advances the moment its own work lands and never
  waits for other areas. Optional verification phases run only when the
  brief names them (default 1 round, explicit N, or until-zero-issues) and
  attach per area — vision/browser only to UI-producing areas, native
  testing only to device-targeting areas; per-area checks stay scoped to
  the area's own files; whole-tree gates run once at the final join. Areas
  carry niche personas distilled from matching `z-*` specialists; model
  pins are per subagent inside the script — implementers default
  GLM-5.3-Flash (HIGH), main-tier GLM-5.3 only on explicit request, and
  vision interpreters are always Flash (the only vision-capable model) —
  so one workflow mixes models across areas and phases. Testing phases
  use the matching
  capture tooling — `agent-browser` (web), `open-computer-use` (desktop),
  `mobilecli` (mobile), `tui-use` (TUI) — with `z-qa-evaluator` /
  `z-native-device-verifier` personas; one physical device or TUI session
  serializes through a single FIFO device-operator subagent. No git
  worktrees/branches/commits — areas edit
  the current checkout directly. A live per-area board shows the pipeline
  while it runs. Fresh script per task, nothing saved. `references/proven-patterns.md`
  catalogues the ten campaign-verified mixed-model workflow shapes (October
  2026, all green) the launcher plans from.
- **`z-project-init`** (global core): initializes, audits, or updates
  per-project niche sub-agents, domain skills, and
  `.zcode/hmziqrs-ai-snapshot.json`.

There are no saved workflow engines and no versioned workflow skills
anymore: the entire previous family (original z-workflow, v2–v13,
z-proflow/z-flashflow/z-liteflow, the domain workflows, and all
workflow-author/planner agents) is retired in `archive/`.

## Cross-harness skills

Every category skill installs for every harness:

- **antislop-copy** (`copy/antislop-copy/`): cuts consumer-facing website copy to the shortest version that still answers what a visitor needs to act, without adding or bending any fact.
- **code-comments** (`coding/code-comments/`): default to no comments; the code carries the meaning. Keeps public contract docs, required safety blocks (such as Rust's `// SAFETY:`), and real constraint notes; keeps functional directives such as shebangs, build tags, and lint suppressions. Removes narration, banners, change history, and commented-out code.
- **test-quality-guardrails** (`coding/test-quality-guardrails/`): stop AI agents from generating bloated, low-value unit tests — rules-file policies with copy-paste CLAUDE.md/AGENTS.md/.cursorrules blocks: default-off test generation, read-only failing tests (never modify or delete a failing test to make it pass), targeted runs in the agent loop with the full suite in CI/hooks, and when tests are worth explicitly asking for (auth, money, parsing, public APIs).
- **test-quality-tdd-agents** (`coding/test-quality-tdd-agents/`): tests-first workflows for AI coding agents — the confirm-fail red-green loop with tests frozen during implementation, humans writing or reviewing the tests as the spec, characterization tests for legacy code, and property-based testing as the better agent assignment than hand-written example tests.
- **test-quality-audit** (`coding/test-quality-audit/`): audit and prune AI-written test suites — mutation testing as the quality gate, coverage as a vanity metric, implementation-coupling and mirroring smells, the "not too many, mostly integration" mix, risk-based coverage allocation, and a promote/flag/delete triage runbook.
- **nsh-component-library** (`coding/nsh/nsh-component-library/`): the app-owned styled layer over `nsh/base` and `nsh_base`: theme file, semantic tokens, wrapping each base component once, a parts map generated from the 0.4.0 types, state styles, and how to prove a control actually draws. Per-project niche: installed by `z-project-init` into NSH projects.
- **nsh-lists-performance** (`coding/nsh/nsh-lists-performance/`): `List` and `virtual_list` that survive cell recycling, row identity, chat and paging patterns, scroll-linked effects, and measuring with `--trace` mount-item counts, including a CI budget. Per-project niche: installed by `z-project-init` into NSH projects.
- **nsh-motion-gestures** (`coding/nsh/nsh-motion-gestures/`): picking the highest-level NSH animation or touch tool: motions, transitions, animated values, layout animations, bound pan, pinch and rotation, the responder, scroll conflicts and reduced motion. Per-project niche: installed by `z-project-init` into NSH projects.
- **nsh-forms-navigation** (`coding/nsh/nsh-forms-navigation/`): native stacks and headers on every platform, `popOnBack` guards, the Android back order, dialogs, controlled inputs, field-to-field keyboard flow, autofill and keeping inputs above the keyboard. Per-project niche: installed by `z-project-init` into NSH projects.
- **nsh-testing** (`coding/nsh/nsh-testing/`): `nsh test` and `nsh_testing`: what a headless pass proves, selectors, network and storage stubs, manual clocks, playing the host app, real-platform runs and CI. Per-project niche: installed by `z-project-init` into NSH projects.
- **nsh-host-embedding** (`coding/nsh/nsh-host-embedding/`): embedding NSH in iOS, Android, macOS, GPUI and web hosts: bundles, the configure-then-load order, the two-way host channel, native components, theme overrides and limits. Per-project niche: installed by `z-project-init` into NSH projects.
- **nsh-signed-delivery** (`coding/nsh/nsh-signed-delivery/`): signed `.nshpkg` delivery: root and release keys, publish, verify, revocation, rollback protection, capabilities, host grants, VM limits and the compatibility promise. Per-project niche: installed by `z-project-init` into NSH projects.
- **rust-i18n** (`languages/rust/rust-i18n/`): Longbridge `rust-i18n` for Rust/GPUI desktop localization — `i18n!`/`t!`, YAML/JSON/TOML locale files, runtime `set_locale`, `gpui-component` string overrides via `rust_i18n::extend!`, and `cargo i18n` extraction.
- **sveltekit-paraglide** (`languages/typescript/sveltekit-paraglide/`): Paraglide JS v3 (with v2 differences) for SvelteKit — Vite plugin, `messages/<locale>.json`, `m.*` runtime, `paraglideMiddleware` and reroute wiring, locale strategies, and SSR/prerender pitfalls.
- **flutter-slang** (`languages/dart/flutter-slang/`): slang v4 for Flutter — `slang.yaml`/`build.yaml`, JSON sources compiled to typed Dart, `context.t`, `LocaleSettings` switching and persistence, drift checks, with the official gen-l10n/ARB alternative.
- **astro-i18n** (`languages/typescript/astro-i18n/`): Astro's built-in i18n routing — `i18n` config, `astro:i18n` helpers, per-locale content collections, the UI-string dictionary recipe, and when to add Paraglide JS.
- **rust-superopt** (`languages/rust/rust-superopt/`): entry point for "make this Rust faster" — benchmarks-first triage across compute vs memory vs lock vs IO (Amdahl), release-profile hygiene, measurement discipline, and per-platform release flags, type and container costs, and codegen-inspection/PGO/BOLT tooling; routes to the other eight rust skills.
- **rust-simd-crates** (`languages/rust/rust-simd-crates/`): adopt an existing SIMD-accelerated crate (JSON, hashing, compression, UTF-8 validation, base64/hex, CRC, FFT/BLAS, crypto, image codecs, search) instead of hand-writing kernels — crate selection, runtime-vs-compile-time dispatch caveats, feature-flag swaps, and the serde_json → simd-json/sonic-rs migration.
- **rust-simd-kernels** (`languages/rust/rust-simd-kernels/`): write, port, and debug hand-written SIMD/vector kernels when crates and the autovectorizer are not enough — std::simd / core::simd / wide / pulp, C-intrinsic ports, `#[target_feature]` and runtime dispatch, codegen verification via cargo-show-asm / llvm-mca / LLVM remarks, hardware instruction costs, and real-time audio DSP.
- **rust-parallel-cache** (`languages/rust/rust-parallel-cache/`): make Rust parallel and cache-friendly at the thread and memory level — rayon pool configuration, work-stealing vs pinned-shard design, false-sharing measurement and padding, cache tiling, NUMA first-touch, Apple Silicon QoS/E-core steering, concurrent maps and hashers, channels, cache eviction, and allocators.
- **rust-fast-architecture** (`languages/rust/rust-fast-architecture/`): architecture-level speed for whole Rust services — contention math, single-writer actors, lock downgrade at commit, write-behind group commit, adaptive linger, pooling, determinism/deterministic-simulation-testing, and the async-runtime chooser.
- **rust-string-perf** (`languages/rust/rust-string-perf/`): string-type selection for Rust — `String`, `Box<str>`, `Arc<str>`, `Cow<str>`, small-string and interning crates, allocation counting, and case-conversion cost.
- **rust-succinct-structures** (`languages/rust/rust-succinct-structures/`): compact integer sets and frozen-key lookups — roaring vs sorted `Vec` vs bitsets, Elias-Fano, rank/select, perfect hashes, adaptive radix trees, and Morton/Hilbert keys.
- **rust-service-comms** (`languages/rust/rust-service-comms/`): wire-stack performance for Rust services — HTTP/1.1 vs h2 vs h3, hyper and tonic tuning, codec costs, wire-format choice, `Bytes` discipline, and router and middleware costs.
- **rust-embedded-storage** (`languages/rust/rust-embedded-storage/`): durable local state in Rust — choosing between fjall, redb, LMDB and SQLite, the per-write durability ladder, mmap vs pwrite, fsync failure handling, and LSM tuning.
- **prd-authoring** (`product/prd-authoring/`): staged pipeline for writing or amending a PRD that agents build from, with levels, stable IDs, Given/When/Then acceptance criteria, and lint and critic gates. Per-project niche: installed by `z-project-init` into projects that need it.
- **site-recon** (`product/site-recon/`): read-only reconnaissance of a public reference website into a discovery pack (archetypes, captures, data model, journeys, gated-area assumptions, parity spec) that a PRD and parity tests are built from. Per-project niche: installed by `z-project-init` into projects that need it.
- **parity-testing** (`testing/parity-testing/`): reference-parity tests that compare a website clone with a versioned capture of its reference site, covering aria-snapshot structure matching, masked pixel diffs of static chrome, journey replay, per-archetype parity scores, and noise and sensitivity calibration. Per-project niche: installed by `z-project-init` into projects that need it.
- **web-spec-audit** (`web-spec/web-spec-audit/`): per-category audit checklists (709 entries across 10 categories) and optional live Website Specification MCP/Markdown lookups for consumer-facing websites, with severity model, overlap map, read-only safety rules, and shell verification commands. Per-project niche: installed by `z-project-init` into projects that need it.

## Install

1. **Point an AI agent at this repo.** It reads `llms.txt` and follows
   [install.md](install.md).
2. **Skills only.** Follow the scoped copy procedure in
   [install.md](install.md): the five baseline category skills install
   globally, selected domain skills per project, and the two harness skills
   only into `~/.zcode/skills/`. Whole-repo installer discovery does not
   enforce these boundaries or the restricted-material access rule.

## Adding content

[AGENTS.md](AGENTS.md) holds the layout conventions: the harness kit under
`harness/zcode/`, cross-harness skills as `<category>/<name>/SKILL.md`,
folder name equal to the frontmatter `name`.

## Model note

Model IDs (`glm-5.3-flash`, `glm-5.3`) resolve against the zai / zai
coding-plan providers. On a provider that doesn't serve them, edit the
`model:` lines or fall back to the built-ins.
