# Project snapshot contract

Use `.zcode/hmziqrs-ai-snapshot.json`, with `schemaVersion: 2`. The snapshot
is an ownership ledger and last-installed baseline, not permission to
read arbitrary paths. Keep one source commit for bundled artifacts; file
hashes identify the actual installed bytes, including dirty source copies.

## Validate before accessing recorded files

Require `sourceRepo: "hmziqrs/ai"`, a supported schema, valid field types,
a full-length source commit SHA per the source repository's hash algorithm
(40 characters for SHA-1, 64 for SHA-256), and lowercase 64-character
SHA-256 digests; the 64-character rule applies to `sha256` fields only,
never to `sourceCommit`.
Every new snapshot carries `schemaVersion`, `sourceRepo`,
`sourceCommit`, `sourceDirty`, `installedAt`, `installed`, and
`readiness`; `inventoryComplete`, `sourceUrl`, `sourceShortCommit`,
`detectedStacks`, `globalCore`, `coverageGaps`, `conflicts`, and
`sourceDirtyNote` are optional.
`installed.externalSkillDependencies` is present whenever
external dependencies were resolved; omit it only when none were
checked. `detectedStacks` holds the D4 matrix row keys, one per matched
row; `sourceShortCommit` is the 7-character short form of
`sourceCommit`; top-level `sourceUrl` is the source repository URL,
distinct from the record-level `file://` store path.
`sourceDirty` is a Boolean for the selected active source files. An
optional `sourceDirtyNote` string may record which selected source paths
were dirty or untracked, making the ledger self-describing without
re-running git.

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

Empty `installed.agents` and `installed.domainSkills` arrays are valid:
they describe a partially-covered project, not a failed install. In a
project with no existing managed snapshot, when no matrix row matched,
install nothing and write no snapshot at all; the run report still names
every detected-but-uncovered stack. A user-requested reconciliation that
empties an existing snapshot instead rewrites that snapshot to the
emptied selection (Step 4). When at least one
row matched while the project also detected stacks no row covers, write
the snapshot normally and record those stacks in `coverageGaps`. With an
empty selection, `sourceDirty` is vacuously false and no git command is
run for it.

`coverageGaps` is an optional array of stack keys, e.g.
`["node-typescript"]`: lowercase-hyphen descriptors of the manifest
evidence for stacks no matrix row covers. It is present only when the project
detected stacks no matrix row covers while at least one other row matched;
omit it when empty.

Set top-level `inventoryComplete: true` only after every managed artifact's
full inventory has been established and verified, including managed
external dependencies. This additive schema-2 field distinguishes complete
inventories from older snapshots that recorded only entrypoints. Missing
or false means incomplete coverage; do not infer completeness from matching
recorded hashes alone. It does not claim ownership of user-managed files
or that all required dependencies are installed.

Set top-level `readiness` to `"complete"` or `"partial"` on every new
snapshot. `"complete"` means every required external dependency of the
selected agents is installed — an empty required set yields `"complete"`;
`"partial"` means blocked or missing externals remain, with the causes
visible in `externalSkillDependencies` statuses and `reason` fields. An
older snapshot missing the field has unknown readiness; never treat it as
complete.

Compare complete source and managed inventories to detect source additions
and removals. User-added destination files are not automatically owned;
retain them and report conflicts only when the plan would affect them.
Do not add unrelated destination files to a fresh snapshot merely because
they exist. Preserve executable modes when copying scripts.

`conflicts` is an optional array of `{path, state, resolution}` records
recording divergence and the proposed or applied resolution; `state` is
one of `locally-modified`, `locally-deleted`, `untracked-collision`, or
`name-collision` (for which `path` is the chosen skill's destination
folder path). A user-added file is recorded as `untracked-collision`
when untracked, `locally-modified` when it displaces a recorded
baseline. It exists so a
deliberately retained stale baseline hash is explicitly explained
instead of implied.

Illustrative snapshot (replace all placeholders with observed values;
include every copied file, not just this sample):

```json
{
  "schemaVersion": 2,
  "inventoryComplete": true,
  "readiness": "complete",
  "sourceRepo": "hmziqrs/ai",
  "sourceUrl": "https://github.com/hmziqrs/ai",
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
      {"name": "rust-superopt", "path": ".agents/skills/rust-superopt/references/measurement.md", "sha256": "<sha256>"},
      {"name": "rust-superopt", "path": ".agents/skills/rust-superopt/references/codegen-tooling.md", "sha256": "<sha256>"}
    ],
    "externalSkillDependencies": [
      {
        "name": "rust-best-practices",
        "status": "present-local",
        "resolvedPath": ".agents/skills/rust-best-practices/SKILL.md",
        "managed": false
      },
      {
        "name": "rust-testing",
        "status": "present-local",
        "resolvedPath": ".agents/skills/rust-testing/SKILL.md",
        "managed": true,
        "sourceUrl": "file://<local-skill-store>/rust-testing",
        "files": [
          {"path": ".agents/skills/rust-testing/SKILL.md", "sha256": "<sha256>"}
        ]
      }
    ]
  }
}
```

`globalCore` declares prerequisites, not ownership or proof that they are
installed; report their observed presence separately. `installedAt` is
the UTC time of the last successful content/selection/metadata change,
recorded at the atomic publish; preserve it and the manifest on an
unchanged rerun.

## External dependencies

Use statuses `present-local`, `present-global`, `missing`, or `blocked`.
Explain incompatible versions or policy restrictions in a `reason` field,
which may annotate any status — including `present-local`, for example a
version-scope observation.
`resolvedPath` is project-relative for local dependencies; for global
availability record an observation of scope, not a portable absolute path.
Omit `resolvedPath` when missing/blocked. `resolvedPath` is a locator for
where a dependency resolves, not an inventory record; the path-uniqueness
rules apply to inventory records (`installed.agents`,
`installed.domainSkills`, and the `files` arrays), not to `resolvedPath`.

A pre-existing user-managed dependency has `managed: false`; observe it
without treating its files as writable. A dependency copied by this setup
has `managed: true`, `sourceUrl` and `sourceRevision` when known, and a
`files` array of `{path, sha256}` records for **every copied regular file**.
For copies from the local skill store, `sourceUrl` records the observed
`file://` location of the copied folder and `sourceRevision` is omitted,
because the upstream revision is unknown. Keep these outside
`domainSkills` so `sourceCommit` is not mistaken for external provenance.
Validate and drift-check them before future updates;
do not update them just because the bundled repo's commit changed. An
explicit external update needs its own resolved source/version. Report
unknown external provenance rather than claiming a reproducible pin.

The Global-Core baseline skills never appear in `externalSkillDependencies`;
the only exception to their observe-only status is an explicitly
requested self-contained-checkout copy, recorded as a domain skill —
they are declared in `globalCore.baselineSkills` and only observed, like
the core agents and harness skills.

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
