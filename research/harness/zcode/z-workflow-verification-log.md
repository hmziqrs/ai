# z-workflow verification log (moved out of the skill)

Moved out of `harness/zcode/skills/z-workflow/references/proven-patterns.md`
on 2026-10-23 so the skill carries only operational material. Nothing in the
skill points here; read this only when the history itself is the task.

## Residue tests (verified live in the original proof campaign)

- **Device lane, serialized:** two device areas queued on ONE operator
  subagent whose FIFO ask-order ran real `xcrun simctl` operations on a
  booted iOS simulator (appearance light → capture; dark → capture), while
  a device-free area finished unblocked in parallel; a flash judge read
  both captures from pixels. Physical-device flow: same shape via
  `mobilecli` / `open-computer-use`.
- **Interactive browser lane:** a subagent loads the `agent-browser` skill
  and drives a REAL browser through its CLI — `open` → `snapshot -i` →
  `eval` → `click @ref` (Playwright-backed) — then reads the live DOM.
  Verified: 3 real clicks moved a counter to "3".
- **Scale ceiling:** 8 concurrent areas (contract max), alternating
  GLM-5.3/GLM-5.3-Flash implementers, per-area `node --check` gates, and a
  join smoke requiring all 8 modules (Σ=36). All green.

## Later live verifications (persona mechanism era, 2026-10-23)

- **Persona lane:** the launcher read exactly one matching specialist
  (`harness/zcode/agents/z-rust-engineer.md`, kit fallback — the
  project had no `.zcode/agents/`), distilled its standards into per-area
  `system` personas, and named the subagents after the specialty
  (`Rust engineer · wc`, `Rust engineer · stats`). Persona delivery is
  per-area, not run-wide: each actor's model-io rollout carried its own
  area's persona text and none of the sibling's phrases. Two-area Rust run
  (binary + library-with-unit-tests), both script gates green (build +
  byte-exact behavior; `cargo test` 6/6), all subagents GLM-5.3-Flash$high
  pins accepted at the coordinator's submission. Contract upgraded later
  the same day (user direction): a persona is now the specialist's WHOLE
  file body verbatim — frontmatter stripped, one adapter line on top, the
  ask wins on conflicts — never a summary.
- **Whole-specialist persona:** the specialist's entire body (4,454 chars
  of `z-rust-engineer.md`) embedded as the subagent's `system` persona
  reached the actor intact — its rollout carried file-body-only strings
  (boundary routing, edition-2024 rules, every routing-table row) that
  never appeared in the ask — and the routing table was actionable, not
  decorative: the implementer loaded `rust-best-practices` (chapters 01,
  05) and `rust-testing` per the table; the area's gate went green
  (`cargo test -p spread`, 15/15), one area on GLM-5.3-Flash$high.
- **Runtime specialist loading (niche campaign):** 20 green niche-mix
  runs (plus 2 precursors) drove the final mechanism — personas load at
  RUN time from the agent file (project `.zcode/agents/` first, then the
  kit), whole body verbatim, with an in-run `contractLine`
  verbatim-quote gate as the durable persona-delivery proof. The full
  campaign catalogue, the evolution record, and the synthesis are
  published as the appendices of the blog post
  `content/drafts/workflow-skills-journey.md` in the blog repository
  (`~/os/blog`), rewritten there in narrative form for readers; they were
  removed from this repo to keep it thin.
