# Project snapshot contract

Use `.zcode/hmziqrs-ai-snapshot.json`, with `schemaVersion: 2`. The snapshot
is an ownership ledger and last-installed baseline, not permission to
read arbitrary paths. Keep one source commit for bundled artifacts; file
hashes identify the actual installed bytes, including dirty source copies.

## Validate before accessing recorded files

Require `sourceRepo: "hmziqrs/ai"`, a supported schema, valid field types,
a full source commit SHA, and lowercase 64-character SHA-256 digests.
`sourceDirty` is a Boolean for the selected active source files.

Each agent record must name an active `z-*` source agent and have exactly
`.zcode/agents/<name>.md` as its path. Each domain-skill record must have
`.agents/skills/<name>/<relative-file>` as its path. Use project-relative
POSIX paths; reject absolute paths, `..`, empty/dot segments, duplicate
paths, conflicting names, symlinks, and any escape through a symlinked
ancestor. Apply the same rules to managed external files. Validate the
snapshot path and its ancestors before reading or replacing it.

Reject recorded paths under `research/` or `archive/`, and references to
known retired material, **before filesystem access**. Determine retirement
from active repo rules and metadata, never by opening old artifacts. If a
record no longer maps to an active source and its status is unknown,
report it for resolution rather than treating it as safe to read/delete.
Do not hash a retired file to decide whether it was locally modified.

## Complete inventories

`installed.agents` and `installed.domainSkills` are arrays of
`{name, path, sha256}` file records. **One record per copied regular file**,
not one per skill. Repeat a skill's `name` for its references, scripts,
assets, and other files. Paths are unique across all managed inventories.
Hash file bytes with SHA-256 after copying; do not hash only `SKILL.md` or
use a directory hash as a substitute. Record `SKILL.md` for every skill.

Set top-level `inventoryComplete: true` only after every managed artifact's
full inventory has been established and verified, including managed
external dependencies. This additive schema-2 field distinguishes complete
inventories from older snapshots that recorded only entrypoints. Missing
or false means incomplete coverage; do not infer completeness from matching
recorded hashes alone. It does not claim ownership of user-managed files
or that all required dependencies are installed.

Compare complete source and managed inventories to detect source additions
and removals. User-added destination files are not automatically owned;
retain them and report conflicts only when the plan would affect them.
Do not add unrelated destination files to a fresh snapshot merely because
they exist. Preserve executable modes when copying scripts.

Illustrative snapshot (replace all placeholders with observed values;
include every copied file, not just this sample):

```json
{
  "schemaVersion": 2,
  "inventoryComplete": true,
  "sourceRepo": "hmziqrs/ai",
  "sourceUrl": "https://github.com/hmziqrs/ai",
  "sourceCommit": "<full-source-commit-sha>",
  "sourceShortCommit": "<short-source-sha>",
  "sourceDirty": false,
  "installedAt": "<UTC ISO-8601 timestamp>",
  "detectedStacks": ["rust"],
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
      {"name": "rust-superopt", "path": ".agents/skills/rust-superopt/references/measurement.md", "sha256": "<sha256>"},
      {"name": "rust-superopt", "path": ".agents/skills/rust-superopt/references/codegen-tooling.md", "sha256": "<sha256>"}
    ],
    "externalSkillDependencies": [
      {
        "name": "rust-best-practices",
        "status": "present-local",
        "resolvedPath": ".agents/skills/rust-best-practices/SKILL.md",
        "managed": false
      }
    ]
  }
}
```

`globalCore` declares prerequisites, not ownership or proof that they are
installed; report their observed presence separately. `installedAt` is
the UTC time of the last successful content/selection/metadata change;
preserve it and the manifest on an unchanged rerun.

## External dependencies

Use statuses `present-local`, `present-global`, `missing`, or `blocked`.
Explain incompatible versions or policy restrictions in a `reason` field.
`resolvedPath` is project-relative for local dependencies; for global
availability record an observation of scope, not a portable absolute path.
Omit `resolvedPath` when missing/blocked.

A pre-existing user-managed dependency has `managed: false`; observe it
without treating its files as writable. A dependency copied by this setup
has `managed: true`, `sourceUrl` and `sourceRevision` when known, and a
`files` array of `{path, sha256}` records for **every copied regular file**.
Keep these outside `domainSkills` so `sourceCommit` is not mistaken for
external provenance. Validate and drift-check them before future updates;
do not update them just because the bundled repo's commit changed. An
explicit external update needs its own resolved source/version. Report
unknown external provenance rather than claiming a reproducible pin.

## Older snapshots and incomplete coverage

Schema 1 and schema-2 snapshots without `inventoryComplete: true` may cover
only `SKILL.md`. Validate that the field is Boolean when present.
Treat missing support-file hashes as **unknown ownership/coverage**, not
proof that those files are unchanged. Audit reports incomplete coverage
without writing anything. During authorized updates, present adoption or
replacement of the untracked support files as a conflict decision. Never
rebaseline a changed file just to make hash verification pass.

For a snapshot without complete coverage, inventory the permitted active
destination skill folders and resolve every previously unrecorded file:
adopt it with authorization, preserve it explicitly as user-managed, or
report the migration incomplete. Files absent from the desired source are
not automatically safe to delete. Set the completeness marker only after
those decisions and full verification; an audit never adds the marker.

A schema-1 snapshot with `personaKitVersion`, `personaKitSha256`, or
`installed.workflowSkills` needs migration assessment. If those records
refer to retired artifacts, stop migration and preserve the original
snapshot; do not inspect, delete, or silently forget the recorded files.
For a supported snapshot containing only active artifacts, preserve its
valid baselines, resolve incomplete inventories, and write schema 2 after
successful copying/verification. Unknown future schemas or malformed
snapshots block mutation; never replace them with an empty manifest.
