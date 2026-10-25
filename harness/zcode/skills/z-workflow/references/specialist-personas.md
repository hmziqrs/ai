# Specialist personas — one source of truth

The `z-*` specialist agent files are the single source of truth for niche
judgment. They are used two ways, from the same file:

1. **Directly** — dispatch the specialist as an agent (Agent tool); the
   definition is the agent.
2. **Inside a workflow** — a workflow subagent's `system` persona is the
   specialist file's whole body, read from the file at RUN time.

## Rules

- **Runtime read, never paste.** Scripts resolve and read the agent file
  when the run executes. The script text never carries a copy of the
  contents — pasted copies go stale the moment the specialist improves,
  and every submission or amendment would re-stream them (v3.14.3 made
  script submission cheaper; keeping bodies out of script text is what
  benefits from that).
- **Resolution chain** (first hit wins; a miss rejects catchably):
  1. `<project>/.zcode/agents/<name>.md` — the project's niche install
     (workspace-relative), then
  2. the kit's `harness/zcode/agents/<name>.md` — absolute path baked by
     the launcher at authoring time (`files.read` accepts absolute paths,
     verified on-platform).
- **Whole body, verbatim**, below one adapter line, frontmatter stripped.
  The adapter: `You are the <name> specialist for one area of a parallel
  workflow. Your full specialist contract follows verbatim — apply it to
  this area's work; where it conflicts with your ask, the ask wins.`
  No summarizing, no trimming, and the skill-routing table stays whole:
  workflow subagents have the Skill tool and DO load the routed skills
  (verified: a `z-rust-engineer` persona made its implementer load
  `rust-best-practices` chapters 01/05 and `rust-testing`).
- **Checkers share the domain specialist.** Auditor specialists
  (`z-security-auditor`, `z-unsafe-ffi-auditor`, `z-web-spec-auditor`)
  are read-only by ask ("audit; do not edit anything").
- **No match → plain persona fallback** (`specialistPersona` returns it).
- **Cost.** Bodies run ~3–8 KB (≈1–2k tokens) per subagent — negligible.
  The outlier is `z-web-spec-auditor` (~65 KB body ≈ 16k tokens): still
  verbatim, but budget it when several auditors fan out.

## Canonical fragment

```ts
const KIT = "/Users/hmziq/ZCodeProject/ai/harness/zcode/agents";
async function specialistPersona(name: string, fallback: string): Promise<string> {
  const adapter =
    `You are the ${name} specialist for one area of a parallel workflow. ` +
    `Your full specialist contract follows verbatim — apply it to this area's work; ` +
    `where it conflicts with your ask, the ask wins.` + "\n\n";
  for (const p of [`.zcode/agents/${name}.md`, `${KIT}/${name}.md`]) {
    try {
      const raw = await files.read(p);
      return adapter + raw.replace(/^---\n[\s\S]*?\n---\n/, "").trim();
    } catch { /* try next source */ }
  }
  return fallback;
}
// usage — persona loaded inside the area's own callback, model pinned:
const persona = await specialistPersona("z-rust-engineer", "You are a careful implementer.");
const impl = agent("Rust engineer · area", { system: persona, model: MODELS.flash });
```

Verified on-platform (2026-10-23): relative read, absolute read, catchable
miss, frontmatter strip, whole-body delivery to the actor's system prompt
(file-body-only strings present in the rollout, absent from the ask), and
routed-skill loading by the persona'd subagent. The niche-mix verification
matrix lives in `references/niche-runs.md`.

## Verifying persona delivery inside the run (the durable way)

Model-io rollout files are PRUNED when a run settles (observed 2026-10-23:
a completed run's actor files disappeared within seconds), so post-hoc
rollout greps are not a dependable verification path. The durable evidence
lives IN the run instead:

- Every persona'd subagent's typed result carries
  `contractLine`: one sentence copied VERBATIM from its specialist
  contract (its system prompt) that most shaped the work.
- The script — which holds the loaded persona text — checks
  `persona.includes(contractLine.trim())`. A subagent that never received
  the body cannot manufacture an exact substring of it. One retry ask
  ("copy it exactly") on a failed check; if it still fails, the area is
  reported done with persona delivery `unverified` — never faked.
- The `specialist()` helper returns `{persona, source}` so the gate knows
  whether a real specialist loaded (`source !== "fallback"`).

```ts
async function specialist(name: string, fallback: string): Promise<{ persona: string; source: string }> {
  const adapter =
    `You are the ${name} specialist for one area of a parallel workflow. ` +
    `Your full specialist contract follows verbatim — apply it to this area's work; ` +
    `where it conflicts with your ask, the ask wins.` + "\n\n";
  for (const p of [`.zcode/agents/${name}.md`, `${KIT}/${name}.md`]) {
    try {
      const raw = await files.read(p);
      return { persona: adapter + raw.replace(/^---\n[\s\S]*?\n---\n/, "").trim(), source: p };
    } catch { /* try next source */ }
  }
  return { persona: fallback, source: "fallback" };
}
```
