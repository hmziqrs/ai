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
// Set KIT to the absolute active agents directory resolved by the launcher.
async function specialistPersona(name: string, fallback: string) {
  const adapter =
    `You are the ${name} specialist for one area of a parallel workflow. ` +
    `Your full specialist contract follows verbatim — apply it to this area's work; ` +
    `where it conflicts with your ask, the ask wins.` + "\n\n";
  for (const p of [`.zcode/agents/${name}.md`, `${KIT}/${name}.md`]) {
    try {
      const raw = await files.read(p);
      const body = raw.replace(/^\uFEFF?---[ \t]*\r?\n[\s\S]*?\r?\n---[ \t]*(?:\r?\n|$)/, "");
      if (body.trim()) return { persona: adapter + body, body, source: p };
    } catch { /* try next source */ }
  }
  return { persona: fallback, body: "", source: "fallback" };
}
// usage — persona loaded inside the area's own callback, model pinned:
const { persona, body, source } = await specialistPersona("z-rust-engineer", "You are a careful implementer.");
const impl = agent("Rust engineer · area", { system: persona, model: MODELS.flash });
```

## Verifying persona delivery inside the run (the durable way)

Model-io rollout files are pruned when a run settles, so post-hoc rollout
greps are not a dependable verification path. The durable evidence lives
IN the run instead:

- Every persona'd subagent's typed result carries a `contractLine` copied
  from one relevant full line of the specialist body. Check the evidence
  against the body, independent of the common adapter or fallback instructions.
  Use one read-only retry to request the quote if needed. If it still fails,
  report persona delivery as `unverified` separately from implementation status.
- A matching line demonstrates the returned evidence matches the supplied
  contract. Retain the source path and model selection in the area result.

```ts
function verifiesContractLine(body: string, contractLine: string): boolean {
  const line = contractLine.trim();
  return line.length > 0 && body.split(/\r?\n/).some(candidate => candidate.trim() === line);
}
```
