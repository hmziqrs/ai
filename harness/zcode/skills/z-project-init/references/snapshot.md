# Project snapshot contract

Use `.zcode/hmziqrs-ai-snapshot.json` (`schemaVersion: 2`) as an ownership ledger and last- installed baseline, not
permission to read arbitrary paths. Keep one `sourceCommit` for all bundled artifacts; file hashes identify the actual
installed bytes, including dirty source copies.

## Schema and path validation

Validate metadata before accessing recorded paths:
- Require `sourceRepo: "hmziqrs/ai"`, supported `schemaVersion`, valid field types, full-length `sourceCommit` (40 hex
  chars SHA-1 / 64 SHA-256), and lowercase 64-char `sha256` digests (never apply the 64-char rule to `sourceCommit`).
- Required top-level fields on new snapshots: `schemaVersion`, `sourceRepo`, `sourceCommit`, `sourceDirty`,
  `installedAt`, `installed`, `readiness`.
- Optional top-level fields: `inventoryComplete`, `sourceUrl` (repo URL, distinct from record- level `file://` store
  paths), `sourceShortCommit` (7-char short SHA), `sourceDirtyNote` (dirty/untracked selected source paths),
  `detectedStacks` (D4 matrix keys, one per matched row), `coverageGaps` (uncovered manifest stack keys when >=1 row
  matched; omit when empty), `globalCore`, `conflicts`.
- `installed.externalSkillDependencies` is present whenever external dependencies were resolved; omit only when none
  were checked.
- Agent records require an active `z-*` source agent name and exact path `.zcode/agents/<name>.md`. Domain-skill records
  require `.agents/skills/<name>/<relative- file>`.
- Use project-relative POSIX paths; reject absolute paths, `..`, empty/dot segments, duplicate paths, conflicting names,
  symlinks, and symlinked ancestor escapes (including on managed externals and the snapshot path itself).
- Reject paths under `research/` or `archive/`, and known retired material, **before filesystem access** (determine
  retirement from active repo metadata, never by opening old artifacts). Unknown unmapped records block and are
  reported, never hashed or deleted.

## Complete inventories, readiness, and conflicts

- `installed.agents` and `installed.domainSkills` hold `{name, path, sha256}` — **one record per copied regular file**
  (repeat `name` for references, scripts, assets; always include `SKILL.md`). Hash copied bytes with SHA-256; paths are
  unique across all managed inventories.
- Empty `agents` and `domainSkills` arrays are valid for partial coverage. If no matrix row matched and no snapshot
  exists, write no snapshot. A reconciliation emptying an existing snapshot rewrites it to empty. With an empty
  selection, `sourceDirty` is vacuously `false` and no git command runs.
- Set `inventoryComplete: true` only after full per-file inventory verification (including managed externals);
  missing/`false` means incomplete coverage, never infer completeness from matching hashes.
- Set `readiness` to `"complete"` (all required externals installed, or none required) or `"partial"` (blocked/missing
  externals remain; causes in `externalSkillDependencies`). Older snapshots missing `readiness` have unknown readiness.
- Compare complete source and managed inventories; preserve user-added files and report conflicts only when affected.
  Preserve executable modes on scripts.
- `conflicts` records `{path, state, resolution}` (`state`: `locally-modified`, `locally- deleted`,
  `untracked-collision`, or `name-collision` where `path` is the chosen skill folder), explaining deliberately retained
  stale baselines.
- `globalCore` declares prerequisites only (never proof of installation). `installedAt` is the UTC ISO-8601 timestamp of
  the last content/selection/metadata change; preserve it and the manifest on a no-op rerun.

```json
{
  "schemaVersion": 2,
  "inventoryComplete": true,
  "readiness": "complete",
  "sourceRepo": "hmziqrs/ai",
  "sourceUrl": "<upstream-repo-url>",
  "sourceCommit": "<full-source-commit-sha>",
  "sourceShortCommit": "<short-source-sha>",
  "sourceDirty": false,
  "installedAt": "<UTC ISO-8601 timestamp>",
  "detectedStacks": ["rust", "rust-optimization"],
  "globalCore": {
    "agents": ["general-pro", "general-flash", "explore-flash", "workflow-launcher"],
    "skills": ["z-workflow", "z-project-init"],
    "baselineSkills": ["antislop-copy", "code-comments", "test-quality-guardrails", "test-quality-tdd-agents", "test-quality-audit"]
  },
  "installed": {
    "agents": [
      {"name": "z-rust-perf-engineer", "path": ".zcode/agents/z-rust-perf-engineer.md", "sha256": "<sha256>"}
    ],
    "domainSkills": [
      {"name": "rust-superopt", "path": ".agents/skills/rust-superopt/SKILL.md", "sha256": "<sha256>"},
      {"name": "rust-superopt", "path": ".agents/skills/rust-superopt/references/measurement.md", "sha256": "<sha256>"}
    ],
    "externalSkillDependencies": [
      {"name": "rust-best-practices", "status": "present-local", "resolvedPath": ".agents/skills/rust-best-practices/SKILL.md", "managed": false},
      {
        "name": "rust-testing",
        "status": "present-local",
        "resolvedPath": ".agents/skills/rust-testing/SKILL.md",
        "managed": true,
        "sourceUrl": "file://<local-skill-store>/rust-testing",
        "files": [{"path": ".agents/skills/rust-testing/SKILL.md", "sha256": "<sha256>"}]
      }
    ]
  }
}
```

## External dependencies

- Statuses: `present-local`, `present-global`, `missing`, `blocked`. Use `reason` on any status (including
  `present-local` for version-scope warnings).
- `resolvedPath` is project-relative for local deps, a scope observation (not an absolute path) for global deps, and
  omitted when `missing`/`blocked`. Path-uniqueness applies to inventory arrays (`agents`, `domainSkills`, `files`), not
  `resolvedPath`.
- User-managed copies use `managed: false` (read-only observation). Setup-copied externals use `managed: true`,
  `sourceUrl` (`file://...` for local store, omitting `sourceRevision` when unknown) and `sourceRevision` when known,
  plus `files: [{path, sha256}]` for every copied regular file. Keep outside `domainSkills`; never update externals just
  because `sourceCommit` changed.
- Global-Core baseline skills never appear in `externalSkillDependencies` (except explicitly requested self-contained
  copies recorded as `domainSkills`).

## Older snapshots and migration

- Snapshots without `inventoryComplete: true` (schema 1 or partial schema 2) may cover only `SKILL.md`; treat missing
  support-file hashes as unknown ownership, never unchanged. Never rebaseline a changed file to pass verification.
- On authorized updates, inventory permitted active destination skill folders and present adoption/preservation choices
  for unrecorded files; set `inventoryComplete: true` only after resolution and verification (audits never write it).
- Schema 1 with `personaKitVersion`, `personaKitSha256`, or `installed.workflowSkills`: if referencing retired
  artifacts, stop migration and preserve the original snapshot without inspecting or deleting recorded files. If
  containing only active artifacts, preserve valid baselines, resolve inventories, and upgrade to schema 2 after
  verification. Unknown or malformed schemas block mutation.
