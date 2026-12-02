---
name: code-comments
description: Write and review code with minimal comments, keeping only public contracts, safety invariants, real constraints, and required directives.
---

# Code Comments

Default to no comments. Express intent through names, types, and structure. Add a comment only when the code itself cannot say it.

## When to Use

Writing, editing, refactoring, generating, or reviewing code in any language, including code samples. Explicit repository or user documentation rules take precedence. Markdown, strings, and example data are not code comments.

## Keep

- **Public contract:** caller obligations, errors, panics, units, ownership, or guarantees.
- **Safety justification:** a required block such as Rust's `// SAFETY:`, stating the invariant that makes the operation sound.
- **Constraint the code cannot express:** a workaround for an external limitation. Cite an issue or spec only if you verified it. Never invent a link.
- **Functional directives**, kept with their exact syntax and placement: shebangs, encoding and build tags, lint or type suppressions (`# type: ignore`, `@ts-expect-error`, `#[allow(...)]`), generator markers, and license headers.

## Remove

- Narration that restates code, such as "Parse the header" above `parse_header`.
- Section banners and change history, such as "now handles the edge case". That belongs in the commit message.
- Commented-out code.
- Prose on private items, unless it is a safety or constraint note.

Remove these from code you are already editing. Do not run a repository-wide comment cleanup unless asked.

## Before You Add One

Ask whether the note states a caller obligation, a safety invariant, or a constraint that code cannot express. Try a better name or a type first. A test or assertion can enforce a constraint without a comment. If none of the three applies, omit the comment.

Aim for 1–3 lines for discretionary notes. Contract and safety docs may run longer when completeness requires it.

## Stale and Unclear Comments

If your change makes a comment wrong, update or delete it. For an unclear comment, inspect immediate callers or local history within scope; if its rationale remains unverified, leave it in place and report it rather than deleting on guesswork.

## Review Mode

When asked to review, report findings with file and line. Edit only when the request authorizes changes.

## Copy-Paste Rule

```text
Comments: default to none. Add one only for a public contract, a required safety invariant, or a constraint the code cannot express. Aim for 1–3 lines for discretionary notes. Never narrate code or add banners, change history, or commented-out code. Preserve shebangs, encoding and build tags, lint and type directives, generator markers, and license headers. Never invent issue or spec links.
```
