# Niche-mix verification runs — specialist personas in real workflows

Every run below used the runtime `specialistPersona()` resolver
(`references/specialist-personas.md`): each workflow subagent's `system`
persona was the whole `z-*` agent file body, read from disk at run time.
Verification per run: (a) deterministic gate green (exit code / test
count / planted-flaw class match), (b) persona delivery proven IN-RUN via
the `contractLine` quote gate — each persona'd subagent returns one
sentence copied verbatim from its specialist contract and the script
checks `persona.includes(contractLine)`; a subagent that never received
the body cannot manufacture an exact substring of it (runs r01–r04
predate the quote gate: they rely on rollout greps captured mid-flight or
on indirect evidence, because model-io rollout files are pruned when a
run settles), (c) subagents pinned GLM-5.3-Flash$high in-script.

| # | Run | Niches mixed (impl × checker) | Gate | Result |
|---|---|---|---|---|
| P1 | Tiny Rust workspace: wc + stats (2026-10-23) | z-rust-engineer × z-rust-engineer (distilled-era precursor) | build + behavior; cargo test 6/6 | green — delivery per-area verified |
| P2 | Whole-specialist persona verification (2026-10-23) | z-rust-engineer (whole-body paste-in precursor) | cargo test 15/15 | green — whole body + routed skill loads verified |

## Batch 1 (r01–r04, 2026-10-23 — rollout-grep era)

| # | Run id | Niches (impl × checker) | Gate | Result |
|---|---|---|---|---|
| r01 | dwfrun-a14cb9f1 | z-rust-async-engineer × z-unsafe-ffi-auditor | cargo test 6/6; 3/3 FFI flaw classes | green — implementer persona HARD-proven mid-flight (3/3 async markers in rollout); auditor matched all classes |
| r02 | dwfrun-28753e3d | z-rust-memory-engineer × z-rust-perf-engineer (review) | cargo test 6/6; 3/3 flaw classes | green — persona: indirect evidence (rollout pruned before grep) |
| r03 | dwfrun-c6301adc | z-rust-simd-engineer + z-rust-engineer (two implementers) | cargo test 8/8 and 7/7 | green — persona: indirect evidence (rollout pruned before grep) |
| r04 | dwfrun-03ac1fdc | z-axum-engineer × z-security-auditor | cargo test 7/7; 3/3 auth flaw classes | green — persona: indirect evidence; implementer honestly reported loading no routed skills because the ask fully predetermined the API |

## Batch 2 (r05–r08, 2026-10-23 — in-run quote-gate era)

| # | Run id | Niches (impl × checker) | Gate | Result |
|---|---|---|---|---|
| r05 | dwfrun-791e0e69 | z-svelte-engineer + z-tanstack-engineer (two implementers) | node --test 9/9 and 7/7 | green — persona verified BOTH areas via contractLine; the tanstack implementer routed and LOADED the `tanstack-query` skill in-run (query-key shape, prefix invalidation) |
| r06 | dwfrun-6712816f | z-astro-engineer + z-elysiajs-engineer (two implementers) | node --test 6/6 and 5/5 | green — persona verified BOTH areas via in-run contractLine membership |
| r08 | dwfrun-120092a4 | z-qa-evaluator (eval) × z-gpui-engineer (review) | verdict fail + 4/4 evidence-gap classes; 3/4 GPUI-violation classes | green — persona verified BOTH areas via contractLine |
| r07 | dwfrun-69e536dc | z-cloudflare-engineer (impl) × z-web-spec-auditor (review, 65 KB corpus persona) | node --test 6/6; 4/4 page-violation classes (19 findings) | green — persona verified BOTH areas via contractLine; oversized persona loads and works fine |

## Batches 3–5 (r09–r20, 2026-10-23 — quote-gate era)

| # | Run id | Niches (impl × checker) | Gate | Result |
|---|---|---|---|---|
| r09 | dwfrun-4a48520f | z-flutter-engineer (review) × z-native-device-verifier (plan review) | 4/5 Flutter-violation classes; 4/4 plan-gap classes | green — persona verified BOTH areas via contractLine |
| r12 | dwfrun-b5682436 | z-rust-simd-engineer + z-rust-engineer (two implementers) | cargo test 5/5 and 6/6 | green — persona verified BOTH areas; r03 pair re-proven under quote gate; digest implementer routed and loaded `rust-best-practices` in-run |
| r10 | dwfrun-7feba964 | z-tauri-integrator (review) × z-svelte-engineer (impl, 2nd use) | 4/4 Tauri-violation classes; node --test 14/14 | green — persona verified BOTH areas; implementer surfaced an ask ambiguity (setCurrent missing-id), chose + tested it; loaded `code-comments` skill in-run |
| r11 | dwfrun-6ce0d633 | z-rust-perf-engineer (impl, 2nd use) × z-rust-memory-engineer (review, 2nd use) | cargo test 5/5; 4/4 layout-waste classes | green — persona verified BOTH areas; r02 pair re-proven under quote gate; implementer disclosed its own first-compile failure honestly |
| r13 | dwfrun-399784ce | z-axum-engineer (impl, 2nd use) × z-security-auditor (review, 2nd use) | cargo test 8/8; 4/4 session-flaw classes | green — persona verified BOTH areas; r04 pair re-proven under quote gate |
| r14 | dwfrun-d012e286 | z-rust-async-engineer (impl, 2nd use) × z-unsafe-ffi-auditor (review, 2nd use) | cargo test 8/8; 3/3 FFI-flaw classes | green — persona verified BOTH areas; r01 pair re-proven under quote gate; implementer routed + loaded `rust-async-patterns`, judged it inapplicable, said so |
| r15 | dwfrun-ad706f11 | z-tanstack-engineer (impl, 2nd use) × z-web-spec-auditor (review, 2nd use) | node --test 7/7; 4/4 spec-gap classes | green — persona verified BOTH areas; implementer disclosed its own fixture bug before the green rerun |

| r16 | dwfrun-5c4cad2f | z-cloudflare-engineer (impl, 2nd use) × z-qa-evaluator (eval, 2nd use) | node --test 5/5; verdict fail + 4/4 evidence-gap classes | green — persona verified BOTH areas; implementer self-verified no real-clock `Date` reads leaked into the module |
| r17 | dwfrun-98f02634 | z-astro-engineer (impl, 2nd use) × z-elysiajs-engineer (impl, 2nd use) | node --test 8/8 and 8/8 | green — persona verified BOTH areas; routes implementer flagged a quirk in the coordinator's own formula, implemented verbatim per ask-wins, and noted it |
| r18 | dwfrun-493d8199 | z-flutter-engineer (impl, pure Dart) × z-gpui-engineer (impl, 2nd use) | dart run exit 0 + ALL PASS; cargo test 6/6 | green — persona verified BOTH areas; fourth language runtime exercised (Dart 3.13.5); ChangeNotifier snapshot pattern emerged unprompted from the persona |
| r19 | dwfrun-098eede8 | z-native-device-verifier (log review, 2nd use) × z-tauri-integrator (conf review, 2nd use) | 4/4 log-gap classes; 4/4 conf-violation classes | green — persona verified BOTH areas |
| r20 | dwfrun-a8786900 | CAPSTONE: z-rust-engineer (impl, 3rd) + z-svelte-engineer (impl, 3rd) + z-security-auditor (review, 3rd) | cargo test 5/5; node --test 7/7; 4/4 flaw classes | green — three niches as sibling areas in ONE run, all personas verified; implementer routed + loaded rust-best-practices/rust-testing/code-comments |

## Synthesis — what to do, what to improve, how it stays generalized

Campaign complete (2026-10-23): **20 niche-mix runs (r01–r20) all green, plus 2
precursors (P1–P2)** — 41 specialist slots across all 19 kit specialists,
every specialist verified at least twice. Real toolchains gated: Rust/cargo,
JS/`node --test`, Dart/`dart run`, plus planted-flaw class-match gates for
review lanes. Never more than 4 workflows in flight at once. Every run from
r05 carries in-run persona proof (contractLine verbatim-membership); r01's
implementer additionally has hard mid-flight rollout evidence; every
batch-1 pair was re-proven under the quote gate (r11, r12, r13, r14).

**What exactly to do (the recipe).**
1. One specialist, one `z-*.md` file — the single source of truth. Direct
   dispatch uses it as the agent definition; workflows read the same file
   at run time. Never paste contents into scripts.
2. Load personas in-script with the canonical `specialist()` resolver
   (project `.zcode/agents/<name>.md` first, then the kit's absolute path,
   catchable miss → plain fallback); frontmatter stripped, one adapter
   line, ask wins on conflicts. Name subagents after the specialty; pin
   models per subagent.
3. Verify delivery in-run: every persona'd subagent returns `contractLine`
   (one sentence copied verbatim from its contract); the script gates
   `persona.includes(contractLine)`, one retry, honestly reported.
4. Gate work deterministically per area (`cargo test`, `node --test`,
   `dart run … ALL PASS`, planted-flaw class match); reviewers read-only.

**What to improve (friction observed, ranked).**
1. Model-io rollouts are pruned when runs settle — never depend on
   post-hoc greps; the in-run quote gate is the durable evidence
   (audit round 1's fix).
2. Fully predetermined asks suppress skill routing: when the ask fixes
   every API detail, implementers honestly load nothing. If you want the
   specialist's skill routing to engage, pin the what and leave the how
   open.
3. Ask quality leaks verbatim: the r17 formula quirk (paginate(0,5) →
   lastPageCount 5) was implemented exactly and flagged — ask-wins means
   implementers will not silently fix a coordinator's own mistakes.
4. Agent definitions cache at session start: a launcher edited mid-session
   keeps its old contract until restart (observed live). Pair kit updates
   with a session restart.
5. The 65 KB `z-web-spec-auditor` body costs ~16k tokens per use — fine
   for one auditor; budget it when several fan out.

**How it stays generalized.** Nothing in the mechanism knows a niche: the
resolver takes any agent file, the adapter is stack-neutral, the quote
gate works for any body with ≥30-character sentences, and the gates are
ordinary deterministic commands. A 20th specialist — or a project-local
one dropped into `.zcode/agents/` — needs zero mechanism change; the
launcher's resolution order picks it up first. The launcher contract
generates this exact shape for every future z-workflow run.

## Audit→fix log

**Round 1 (after batch 1, 2026-10-23):** model-io rollout files are pruned
when a run settles — r02's actor files vanished before verification and
r03's disappeared seconds after an `ls`. Post-hoc rollout greps are
therefore not dependable. Fix: every run from r05 on carries the in-run
`contractLine` verbatim-quote membership gate (recorded in
`specialist-personas.md`), making each run self-verifying and durable in
its own journal. Follow-up: the niche pairs of any run whose persona
evidence is only indirect (r02, r03, possibly r04) get a re-proof run
with the quote gate before the campaign is called complete.
