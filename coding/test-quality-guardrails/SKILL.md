---
name: test-quality-guardrails
description: Author or revise repository testing policies for AI coding agents when asked to configure test generation, test changes, verification, or enforcement, rather than during ordinary coding work.
---

# Repository Test Policies for AI Agents

Produce a focused testing policy for the repository's agent instructions, separating team choices from safeguards against changing acceptance criteria to obtain a passing run.

## When to Use

Use for requests to create, diagnose, or revise testing rules in `CLAUDE.md`, `AGENTS.md`, `.cursorrules`, or an equivalent repository policy. Writing a regression test or reviewing a suite does not require changing repository policy.

## Establish the Policy Scope

Read existing agent instructions, testing commands, and relevant CI checks. Identify the reported behavior to address, keep the output explicit (proposal, copy-ready block, or file edit), and edit instructions only when authorized. Record decisions on:

- When agents may add tests, including focused regression protection.
- Which acceptance tests are fixed and which tests agents may maintain.
- Which checks run during iteration, before completion, and in CI.
- Whether any enforcement mechanism is requested and supported by the harness.

Keep command tutorials and unrelated conventions out of the policy; do not pad instructions with commands agents already know.

## Choose a Test-Generation Policy

Preserve the team's chosen policy. When none is specified, propose focused tests that establish requested behavior or protect a bug fix at observable boundaries, avoiding coverage-driven expansion and repeated assertions of implementation details.

If the team explicitly wants generation only on request, use this alternative in place of the `### Adding tests` paragraph below (never combine contradictory policies):

```markdown
Add tests only when the user's request authorizes them, or as a targeted
regression check when implementation uncovers a concrete new risk (never
unrequested suite expansion). A failing check or a coverage suggestion alone
does not authorize generating replacement tests. Continue to run the relevant
existing checks for implementation changes.
```

## Copy-Ready Core Policy

Adapt this block to existing repository rules, preserving specific commands and required checks:

```markdown
## Testing with coding agents

### Adding tests

Add focused tests when needed to establish the requested behavior or prevent
a bug's recurrence, within the repository's testing policy and task scope.
Base assertions on intended behavior and acceptance criteria. Avoid expanding
the suite merely to increase coverage or reproduce implementation details.

### Changing tests

Do not delete, skip, deselect, or weaken a test merely to obtain a passing run.
Diagnose failures before changing implementation or expectations.
Preserve acceptance criteria unless the task authorizes a contract change.
When that change requires test maintenance, explain the old and new behavior
and show the corresponding test diff for normal review.

Do not blindly regenerate snapshots or golden files. Explain the failure's
cause, identify the intended change, and inspect every changed expectation.
If the expected behavior is unresolved, report the conflict rather than
choosing whichever expectation makes the implementation pass.

### Running checks

Use relevant filtered checks while iterating. Run the broader checks required
by repository policy at completion or in CI, and report their actual status.
Keep required checks enabled. Targeted iteration does not replace those gates.

After changing the implementation or test setup, rerun the affected checks.
Avoid repeating an unchanged failing command without a new diagnostic reason.
If progress is blocked, report the command, failure, and remaining uncertainty.
Do not add verification passes after the required evidence is complete.

### Reporting results

State which checks ran, what passed or failed, and what was not verified.
Distinguish local results from pending CI results.
Explain any changed expectations and the behavior that authorized them.
```

## Set Verification Boundaries & Enforcement

Use filtered test runs for fast iteration while preserving broader completion/CI requirements; if selective checks use a nightly full-suite backstop, name that arrangement and its limits. Distinguish a new implementation attempt from unchanged repetition with an explicit retry budget when needed.

Add enforcement only when requested and supported by the current harness (e.g., Stop hooks or hash checks for explicitly frozen acceptance tests). Enforce protected test and runner/check config paths outside the writing agent—via CI path checks, CODEOWNERS, or a separate review step, never self-enforced by the writer—while retaining an authorized path for intended contract updates and never freezing every test incidentally.

## Review and Deliver

Check the proposed policy against a routine bug fix, an authorized contract change, and a persistent failing check, removing conflicting rules. Deliver the proposal or diff with the chosen generation mode, verification responsibilities, and enforcement limitations; never claim that writing a policy proves it will be followed.
