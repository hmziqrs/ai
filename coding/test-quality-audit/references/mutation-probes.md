# Bounded Mutation Probes

Read this only when an audit warrants a mutation probe within the authorized scope. Mutation feedback guides targeted improvements, but no score proves a suite protects its specification.

## Prepare a Reversible Probe

1. Identify a plausible fault in the reviewed behavior and its expected outcome.
2. Establish a passing relevant baseline; investigate existing failures first.
3. Preserve current work and use an isolated, reversible change. Never leave a fault in the working implementation.
4. Evaluate one fault at a time so attribution remains clear.

Use an existing mutation tool when available (e.g., StrykerJS, mutmut, cargo-mutants). An AI-proposed fault is optional and needs no new framework; give a separate proposing session implementation context without tests so fault selection is not tailored to evade visible assertions:

```text
Propose one small, realistic behavioral fault in the selected function.
Use implementation context only. Return the changed expression, intended
behavioral difference, and a reversible patch for review.
```

Review the proposal before applying it and record what changed openly in the audit.

## Interpret and Restore

| Outcome | Evidence to retain |
| --- | --- |
| Detected | A relevant assertion fails because of the intended behavioral fault. |
| Survived | A valid behavior-changing fault runs and the relevant checks pass. |
| Invalid or inconclusive | Compilation, harness, unrelated failure, or uncertain behavior prevents attribution. |
| Duplicate | The fault repeats an already evaluated case. |

Separate non-compiling and duplicate mutants from assertion-quality evidence; report uncertainty rather than inflating a score. Restore each fault before the next probe, verify the final unmutated baseline, and summarize unresolved surviving faults as questions about behavior or protection. Do not delete a test merely because it detected none of the selected faults.
