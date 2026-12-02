---
name: test-quality-audit
description: Assess an existing test suite when an audit or evidence of weak protection warrants it, and produce ranked findings or authorized pruning with verification.
---

# Audit Existing Test Suites

Assess which behaviors a suite protects and where its maintenance cost buys little evidence. Return reviewable findings, and change tests only within the user's authorized scope and repository testing policy.

## When to Use

Use for requests to audit inherited or generated tests, investigate escaped defects despite green runs, or assess proposed test pruning. Ordinary bug fixes and feature work do not require a suite audit.

## Establish Scope and Baseline

Start with the requested module, recent escaped defect, or critical user flow. Prefer a risk-based sample over an unrequested repository-wide investigation. Record before interpreting results:

- **Audit mode:** findings only, or changes already authorized by the user.
- **Scope:** modules, flows, sampled tests, shared test fixtures, test-runner/harness config, and important areas left unexamined.
- **Expected behavior:** specification, acceptance criteria, or known regression.
- **Baseline:** relevant command, result, existing failures, and environment limits.

Run the relevant existing checks before changing tests. If checks cannot run, continue static review and state that limitation. A failed baseline prevents attributing later failures to an audit probe; never claim a passing run that was skipped.

Treat coverage, pass counts, and mutation scores as navigation aids rather than proof of fault detection—especially when the implementation itself may already be wrong.

## Review Behavior and Assertions

For each sampled test, identify the behavior, input, expected outcome, and source of that expectation. Compare against intent rather than an oracle copied from the implementation, and treat unexplained current behavior as a characterization candidate rather than an approved contract.

| Signal | Question to resolve |
| --- | --- |
| Expected result repeats production logic | What independent requirement establishes the answer? |
| Assertion checks calls or private helpers | Does the interaction itself matter to the contract? |
| Weak assertion or empty body | What incorrect outcome could still pass? |
| Tests fail after internal refactoring | Did observable behavior change, or only implementation? |
| Repetitive cases | Do they protect distinct behaviors or the same case repeatedly? |
| Unspecified ordering | Does the contract guarantee order? |

Evaluate mocks in context: determine whether a mock excludes the interaction the test claims to validate, while preserving useful checks of interaction contracts. Missing failure history is a confidence gap—use a controlled fault when justified, but do not reject a useful regression test solely because it was written after implementation.

## Check Protection Across Test Levels

Map the sampled critical flow to what unit, integration, and end-to-end checks exercise, and identify untested boundaries or assembled behaviors. Name the specific risk behind expensive checks; any live probe must fit the requested scope, repository policy, credentials, and cost.

## Use Mutation Evidence Selectively

Use a bounded mutation probe when uncertainty about an assertion's sensitivity justifies its cost: introduce one reversible single-line fault in the target branch/predicate, run the scoped test, confirm whether it fails, and revert immediately. Prefer existing tooling and a small scope; do not install tools or add CI gates merely to complete an audit. For the full procedure, read [the mutation procedure](references/mutation-probes.md).

- A behavior-attributable failure shows sensitivity to that specific fault.
- A valid surviving mutation raises a question about the fault or requirement.
- Separate invalid, non-compiling, duplicate, or harness-failing mutations from interpretable outcomes.
- Killing no selected mutants does not prove a test is worthless; matching scores before and after pruning do not prove equal protection.

## Propose or Apply Dispositions

Assign dispositions with reasons:

- **Keep:** meaningful behavior with a justified expectation.
- **Improve:** a specific gap, coupling issue, or flaky assumption needs correction.
- **Clarify:** the intended behavior is unresolved.
- **Remove:** demonstrated redundancy or irrelevance, with remaining protection named.

For findings-only audits, return proposals. When pruning is authorized, apply supported changes without inventing another approval step, preserving critical-flow protection through retention or replacement. Never weaken, skip, or regenerate failing tests merely to make the run green—diagnose the failure and review any resulting change. After changes, rerun the same relevant baseline (and compare interpretable fault cases if mutation evidence was used), reporting any lost protection or unresolved failure.

## Report Findings

Rank findings by behavioral risk with path, observable evidence, impact, and proposed disposition, stating uncertainty where intent or execution evidence is missing:

```text
Path: tests/cart.test.ts
Evidence: expected total repeats the production discount formula.
Risk: the same formula error can make implementation and expectation agree.
Disposition: improve using the documented discount examples.
Validation: existing check passes; no controlled fault was evaluated.
```

Finish with scope examined, checks performed, changes made, and limitations. Do not present a sampled review as a whole-suite judgment.
