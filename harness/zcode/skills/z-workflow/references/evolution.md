# How `z-workflow` evolved

This is a reconstruction of the workflow experiments in this repository's
Git history, archived skill snapshots, research notes, and current
documentation. It records the direction of each iteration, what it tried to
solve, and what the surviving design kept. Commit subjects and dates establish
sequence; archived skill snapshots establish intended behavior. Neither proves
that a design improved the experience of shipping software. The numbered
experimental engines are retired; the current `z-workflow` contract is the
only active workflow skill.

## Timeline

| Period | Experiment | What changed | What the next step taught us |
|---|---|---|---|
| Sep 7 | Subagents and first workflow skills | `z-workflow` and `z-liteflow` established the ZCode orchestration layer. Dynamic skill discovery and opt-in plugin selection for vision/testing followed in the same early sequence. | Start with the harness's agents and discovery rather than hardcoding every capability into a workflow. |
| Sep 7–20 | Model variants and GPUI specialization | `z-flashflow` removed the router phase and standardized on Flash; `z-proflow` explored an all-Pro loop; GPUI got a domain-specific workflow. | Model and domain differences can matter, but each named profile adds a thing to install, select, and maintain. |
| Sep 22 | Shared multi-workflow engine | `zflow-engine` turned workflows into reusable chains and definitions; the `v1.0.0` tag marks the engine port. | Reuse moved effort from authoring a run to maintaining the orchestration product itself. |
| Sep 28–29 | More niche workflows | Tauri and Rust optimization workflows added domain-specific routing and process. | Keep domain expertise where it helps the task, without assuming each specialty needs its own orchestration system. |
| Oct 14–23 | Dynamic runs and capability accretion | A single-run multi-agent refactor aimed to replace static chains. Subsequent work added sizing dials, safe Git rules, vision, test/capture lanes, parallel areas, specialist personas, delegated planning, and per-subagent model pins so one run could mix model tiers while keeping vision work on Flash. The Oct 14 refactor commit explicitly says it was unverified, listed nine compile errors, and said not to install it. | A capability is not an improvement just because it can be added. A generated one-off script can be easier to adapt than a new permanent layer. |
| Oct 14–19 | Shipflow autonomy detour | Shipflow moved from a Rust/Svelte queue engine to a framework-agnostic, prompt-only autopilot spanning issue triage, planning, implementation, GitHub delivery, and feedback. The design research called out uncertainty in its oracle and validation; the full autonomous layer was retired on Oct 19. | Simulating a product loop does not produce the user's feedback. The useful loop starts when people use the shipped product. |
| Oct 21–22 | Numbered workflow-engine experiments | Versions 10–13 tried author-level plan checking, early hand-off, preflight, run preparation, reusable fragments, and then a standalone chain engine. | The iterations accelerated experimentation with orchestration, but also multiplied code, compatibility assumptions, and docs. Version count is not user value. |
| Oct 22–23 | Return to the bundled harness capability | The versioned engines and profile workflows were retired. The active skill uses bundled `dynamic-workflows`, one fresh script for each genuinely multi-area task, independent area chains, and checks only when requested. | Keep the harness thin. Ship a useful increment, then spend effort on feedback from actual use. |

## The numbered version trail

The retired snapshots preserve V2–V13. V2–V9 first appear together in commit
`5cb8dfa` on Oct 21, so the repository does not give them separate commit
dates; their order below comes from the version labels and snapshot contracts.
V10–V13 have individual dated commits.

| Versions | Design direction | What changed or was learned |
|---|---|---|
| V2 | Heavy planning and verification | Flash scouts fed a Pro synthesizer/author; persistent scripts and fresh judge/fix loops aimed for zero unresolved findings. |
| V3 | Time-to-runnable | One Pro author combined exploration, planning, and script writing; scouts were reserved for independent unknowns. |
| V4 | Parallel MVP work | Independent area state machines replaced the plan-audit gate; tests, QA, audits, and out-of-scope fixes became opt-in. |
| V5–V7 | Maintained engines | V5 introduced a tested, data-driven scheduler with a delegated configurator; V6 tightened validation and recovery; V7 added setup and worktree recovery. V7's snapshot says analysis of channel/future restoration had stalled. |
| V8 | Composable workflow pieces | Typed source pieces assembled self-contained runs, with optional check and capture pieces rather than runtime imports. |
| V9 | Authored plans and capture lanes | A dedicated Flash author assembled plans from maintained pieces; plan-audit remained an optional phase, alongside expanded browser, TUI, native, and mobile checks. |
| V10 (Oct 21) | Author-level plan check | Moved plan checking into the author's preparation and removed V9's separate plan-audit phase. V9 already used one pass for requested reviews. |
| V11 (Oct 21) | Early hand-off | Stage A implemented, gated, and committed areas so dependents could start; stage B streamed read-only checks and gated the final result. Only repairs the user authorized could send findings back into implementation. |
| V12 (Oct 22) | Lifecycle and preparation | Added preflight/run preparation and guarded delivery/bootstrap behavior. |
| V13 (Oct 22) | Standalone chain engine | Returned to a maintained engine with coordinator-led area classification, per-area plan/implement/vision/judge chains, and channel/device serialization. |

The initial sequence is visible in commits `0e9c270`, `d293ba5`, `190f01a`,
`af281f6`, `2e87249`, `aeee0d7`, `f966975`, and `1a9af41`; the later niche
workflows are `9ac1227` and `732c069`. The dynamic-workflow and autonomy sequence is visible in
`46c9b40`, `8535302`, `b778847`, `81e2ca2`, `17ca24e`, `c7259a0`, `a32dc66`,
`a993f71`, `e845417`, and `9d20f09`. The V2–V9 snapshots were added in
`5cb8dfa`; later versioned engine commits include `1df8f31`, `3d89204`,
`2092e73`, `2fa34d1`, `1f60e38`, and `e762169`; the active contract is
`c730bfd`. Archived snapshots under `archive/skills/z-workflow-v2/` through
`z-workflow-v13/` describe the intended contracts for each version. They are
useful for understanding the designs, not evidence that every proposed check
or safeguard worked in a real product cycle.

Related research notes preserve the rationale and limits of those proposals:
`research/harness/zcode/zflow-migration-plan.md` documents the move away from
static engines; `research/harness/zcode/autopilot-design.md` is explicitly a
design proposal rather than verified runtime evidence; and
`research/coding/test-quality/ai-generated-tests-research.md` surveys mixed
evidence about AI-generated tests and verification. These notes informed the
retrospective but are research material, not installable skills.

## What survived

- Delegate only when the work has independent areas. A small task stays inline.
- Let independent areas proceed without waiting at global phase gates.
- Keep verification proportional to the brief. An audit is not a proxy for
  user feedback, and repeated automated critique does not automatically improve
  the product.
- Prefer observable behavior and a usable MVP over polishing hypothetical bugs
  or adding process before anyone has tried the feature.
- Reach for ordinary harness capabilities first. Add a layer only when a
  concrete user problem justifies the cost of building, explaining, and
  maintaining it.
- Treat model choice, specialist personas, browser/device capture, and visual
  review as targeted tools, not mandatory ceremony.
- Make one disposable run for the task. Avoid a standing engine unless repeated
  real use demonstrates that maintaining it is cheaper than generating a run.

## Limits of this reconstruction

The Git timeline can tell us what was committed and when. It cannot establish
that each feature improved a user's experience, nor give reliable comparative
timings for every version. The conclusions above combine the recorded design
sequence with the project owner's retrospective. If publishing claims about
performance or quality, attach a specific run, user outcome, or measurement.
