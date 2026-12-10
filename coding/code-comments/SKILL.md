---
name: code-comments
description: Required before every code change or review, in any language, even a one-line edit. Bans code comments, including JSDoc, docstrings, and one-line notes. Zero is the standard.
---

# Code Comments

**Write zero comments.** The reference repository, `~/brand`, has 16 in 123,000 lines, and 99% of its files have none. Hold every project to that.

If code needs a comment, the code is not finished. Rename it, split it, type it, or test it until there is nothing left to say.

A direct user request wins. So does a written repository rule. Existing comments are not a rule.

## The Only Comment You May Write

One line that starts with lowercase `why:`, in the language's own marker (`// why: …`, `# why: …`). All three must hold:

1. It states a fact about something **outside this code**: a tool, API, browser, file format, or law.
2. Without it, a good engineer would "fix" the code and break it.
3. No name, type, test, or error message can carry it.

```ts
// why: tsup's clean skips dot-files, so a stamp left in place would vouch for a failed build.
```

Fail one, and there is no comment. Pass all three, and the line is **mandatory**, because losing that fact causes the next bug.

When the task itself says an outside program breaks, drops, or misreads something, that fact passes. **Write the line before you finish.** A good constant name does not replace it: `MAX_BATCH = 50` says what, and only `// why: the API drops rows past 50 without an error.` stops someone raising it.

One line. Never two, never a block. Putting `why:` in front of a description, TODO, plan, or bit of history does not make it legal.

## Banned

| You want to write | Do this instead |
|---|---|
| JSDoc or a docstring, even on a public export | Let the signature speak. Units: `type Milliseconds = number`. Failures: a named error class |
| What the code does | Delete it |
| A section banner or `#region` | Extract a function or a file |
| What a number or regex means | Name the constant |
| An edge case | Write a test whose title says it |
| "Call X first" | Throw an error that says so |
| A TODO | Do it, or tell the user |
| History, or "now handles…" | Put it in the commit message |
| Commented-out code | Delete it |

This covers tests, config, CSS, HTML, YAML, SQL, shell, SVG, and code samples. Never change behavior or rename a public symbol just to lose a comment.

## Machine-Read Lines Stay

Keep these exactly as they are: shebangs, build tags, bundler hints such as `@__PURE__` and `webpackChunkName`, generator markers, license headers, `// SAFETY:` on unsafe code, `# Safety` on public unsafe functions, and docs that a lint or doc build fails without.

`/** @deprecated use X */` above an export is allowed and must name the replacement.

Never add a suppression such as `@ts-ignore` or `eslint-disable`. Fix the code. Leave an existing one only when fixing it is outside the task, and report it.

## Leave Every File Clean

Delete every banned comment in **every file you edit**, not only on your lines. Do not open other files just to clean them. In someone else's repository, clean only the code you change.

For each comment you find:

- **It passes the three tests:** rewrite it as one `why:` line.
- **It holds a fact the code lacks,** such as a unit, range, or failure: move it into the code first, then delete it. `/** Seconds. */ delay: number` becomes `delay: Seconds` with `type Seconds = number`. Never delete the only record of a unit.
- **You cannot tell:** check history and callers. Keep it only if you confirm an outside fact. Otherwise delete it and tell the user.
- **Anything else:** delete it.

**Before you finish, search every file you edited for comment markers.** Each hit must be a `why:` line or machine-read. Expect zero. If you count two, you are rationalizing. Then check the task once more for an outside fact you dropped.

## Excuses That Do Not Work

- *"It is a public API."* The types are the documentation.
- *"The file already has comments."* Then delete those too.
- *"It is complicated."* Split it and name the parts.
- *"It is only one line."* So is every other bad comment.
- *"It helps the next reader."* The next reader reads code.

## hmziq-brand Repositories

`hmziq-brand check` enforces this where `comments` is on. Run it when you finish. With `--since`, it hides old comments.

It accepts only `// why: …`; `/* why: … */` in CSS, Astro, Svelte, and HTML script or style blocks; `/** @deprecated … */` above an export; `/** @type {…} */` in `.js`, `.mjs`, and `.cjs`; `/// <reference … />`; and the shebang of a `package.json` bin. It rejects HTML comments, `@ts-expect-error`, and most machine-read lines. If it rejects one that must stay, exempt the path in `brand.config` or report it.

It never scans YAML, TOML, shell, SVG, or `.d.ts` files. The ban still applies there.

## Reviewing

Every comment the diff adds or changes is a finding unless it is a legal `why:` line or machine-read. Give file and line. One-liners and JSDoc count. A missing `why:` line for an outside fact is also a finding. Do not report untouched comments. Edit only when asked.

## Rule for AGENTS.md

```text
Load the `code-comments` skill before writing, editing, or reviewing code.
```
