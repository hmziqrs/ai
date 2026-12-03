---
name: test-quality-tdd-agents
description: Design and update focused behavioral tests for bug fixes, new behavior, or legacy changes, choosing regression tests, TDD, characterization, or properties when the task calls for them.
---

# Behavioral Test Design with AI Coding Agents

Turn intended behavior into executable checks. Choose a workflow that fits the requested change, preserve its source of truth, and report what execution proved.

## When to Use

Use this skill for requests to write or update behavioral tests, reproduce a bug, use TDD, capture legacy behavior, or check a specified invariant. Cosmetic edits alone do not need this workflow.

Repository policy configuration belongs to `test-quality-guardrails`. Assessing or pruning an existing suite belongs to `test-quality-audit`. Neither sibling skill is a prerequisite for writing a focused test.

## Choose the Mode

| Situation | Mode | Source of expected results |
| --- | --- | --- |
| A reported bug has an agreed expected result | Regression | Reproducer plus intended behavior |
| New behavior has acceptance criteria | TDD when useful or requested | Criteria and input/output examples |
| Legacy behavior must survive a change | Characterization | Observed execution, labeled as observation |
| A rule must hold across a meaningful input domain | Property | Approved invariant and domain constraints |

Keep the work proportional to the change. Do not impose TDD or property testing on every task; these are selectable techniques rather than universal mandates.

## Establish the Oracle

1. Read the request, relevant acceptance criteria, and repository testing policy.
2. Locate the changed boundary and a maintained test showing local conventions.
3. State the expected behavior and its authority in one sentence.
4. Resolve material ambiguity from available specifications or user context; ask only when the intended result remains undecidable.

Existing implementation can explain setup and reachable paths, but cannot certify its own behavior as correct. Separate a captured observation from an approved requirement.

Preserve existing user authorization and repository workflow. When acceptance files are read-only, add an isolated test in a writable test area with its own fixtures or read-only reuse. Leave protected tests, fixtures, and runner settings unchanged and inspect the diff for accidental changes before reporting.

## Write the Smallest Useful Behavioral Check

Select the level that can expose the defect:

- Assert the observable result, including the consequential error or boundary case.
- Where a fixture adds uncertainty, give the regression and the nearest valid control separate cases with separate expected outcomes. The control exercises the same entry point and shows the rejection is specific to the defect.
- Prefer a real interaction where mocking it would hide the failure being checked.
- Use integration or end-to-end checks when the risk is in assembled behavior.
- Avoid repetitive cases, coverage targets that add no distinct behavior, and copying flaky assumptions (such as unspecified collection ordering) from context.

## Run Regression or TDD Work

For a bug fix, reproduce the agreed incorrect behavior before changing it when feasible. For TDD, write the behavior check before implementation:

1. **Red:** execute the regression on the unchanged implementation. Name the command, case, expected result, and actual assertion failure or output. An import error, broken harness, or unavailable dependency does not establish red. Check that the valid control passes if you added one.
2. **Green:** make the smallest implementation change that satisfies the behavior, keeping expectations tied to the requirement while iterating.
3. **Review:** check whether the implementation overfits the examples and whether refactoring improves it; make no extra edit if no useful refactor exists.
4. **Verify:** rerun affected checks after changes, following repository policy.

If the implementation already passes, inspect whether the test exercises the requested behavior or duplicates existing coverage. Report that an original failure was not demonstrated; never invent execution evidence or declare a post-implementation test worthless solely for its timing.

Never delete, skip, or weaken an assertion to force green. If an authorized contract changes or a test is wrong, explain the conflict and authority for the new expectation, or report contract conflicts to the owner for read-only human-owned acceptance suites.

## Capture Legacy Behavior

Run the existing behavior before pinning it and record the observed output or error. Label captures as observations (e.g. `currently_does_<behavior>`) and keep them separate from contract regressions. A surprising or unavailable result stays an open observation until reproduced. Promotion into a requirement needs an authoritative decision. For a characterization task, read [the capture procedure](references/characterization.md).

## Check Properties When Justified

Use a property when a reviewed invariant expresses more than a list of examples. Establish the input domain and its boundaries before writing generators, and verify the harness exercises the invariant rather than recomputing the implementation or wrapping ordinary examples. For a property task, read [the property procedure](references/properties.md).

## Verify and Report

Use the repository's required commands and selected tests during iteration, broadening checks when changed behavior or repository policy requires it. Selective local runs do not replace required CI checks, and a full suite on every edit is not universally required.

Report the behavior checked, its source of truth, commands run, outcomes, omitted checks, and remaining uncertainty:

- Distinguish a demonstrated assertion failure from an execution blocker.
- State what was not verified rather than claiming broad confidence from narrow runs.
- Do not add repeated runs without a changed implementation, failure diagnosis, or unresolved verification question.
