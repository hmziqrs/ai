# Property Procedure

Read this reference when a task has an invariant worth checking over generated inputs.

## Establish the Property Before the Harness

Record the task's behavioral contract:

- The human-approved invariant and the authority for it.
- The valid input domain and relevant boundaries.
- The observable result that would falsify the property.

When missing, derive a proposal from the authorized specification and resolve ambiguity before treating it as an oracle. Never infer a requirement from the implementation being tested.

## Review What the Harness Checks

Use the repository's property-testing tool when available. Confirm generated inputs exercise the stated domain and the assertion states the invariant—a handful of examples inside a property framework does not provide the intended input search.

Check that the assertion can fail for a violated invariant and avoid trivially true claims. Never weaken the invariant or discard failing inputs merely to achieve green; report a falsifying input and violated rule, changing implementation only when authorized. Task block:

```text
Implement the approved invariant over the agreed input domain.
Check that generated inputs include the specified boundaries.
Assert the observable rule rather than a copy of the implementation.
On failure, report the input and violated invariant without weakening either.
Stay within this task's authorization for implementation changes.
```
