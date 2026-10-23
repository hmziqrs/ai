# archive/

Retired legacy material — the pre-2026-10 workflow family and its
subagents. Nothing here is active, installable, or discovered.

**Never read anything in this directory — absolute rule, no exceptions**
(see AGENTS.md). No opening, grepping, listing for content, or
"just checking" — not for context, not for curiosity, not because a task
seems related. The ONLY permitted interaction is a mechanical
restoration the user explicitly requests: move first, without reading.

Restoration is move-only:

```sh
git mv archive/skills/<name> harness/zcode/skills/<name>
git mv archive/skills/<name>/SKILL.snapshot.md harness/zcode/skills/<name>/SKILL.md
git mv archive/agents/<name>.md harness/zcode/agents/<name>.md
```

Only AFTER a file is back in the active tree may it be read like any
other active file. Git history before each move holds the original
layout.

Contents (for this README only, written at archive time):
- `skills/` — z-workflow v1 (original) through v13, the z-proflow /
  z-flashflow / z-liteflow profiles, and the niche z-gpui-workflow /
  z-tauri-workflow / z-super-rustflow skills, each `SKILL.md` renamed
  `SKILL.snapshot.md` so no discovery path picks it up.
- `agents/` — workflow-author, workflow-author-flash, workflow-planner,
  workflow-planner-flash, and workflow-author-v9 through v12.
- `saved-workflows/` — retired saved engines pulled out of
  `~/.zcode/workflows/`.
- `scripts/` — the retired persona checker.
