# ai

Agents and skills for ZCode. Most of the skills also work in other coding agents.

## Install

Paste this into your agent:

```text
Read https://github.com/hmziqrs/ai/blob/master/install.md and follow it.
```

Then, in each project you want to set up:

```text
Run z-project-init on this project.
```

Restart ZCode to load new agents.

The agents use GLM-5.3 and GLM-5.3-Flash through Z.ai. To use another provider, edit the `model:` line in each agent file.

## Agents

| Agent | Use it for |
|---|---|
| [general-flash](harness/zcode/agents/general-flash.md) | Routine work that's easy to check |
| [general-pro](harness/zcode/agents/general-pro.md) | Complex code and audit verdicts |
| [explore-flash](harness/zcode/agents/explore-flash.md) | Read-only search and code audits |
| [workflow-launcher](harness/zcode/agents/workflow-launcher.md) | Starting z-workflow runs |

z-project-init adds [specialists](harness/zcode/agents/) to match your project, such as Rust, Next.js, or Flutter.

## Skills

| For | Skills |
|---|---|
| Running tasks in parallel (ZCode only) | [z-workflow](harness/zcode/skills/z-workflow/SKILL.md) |
| Setting up a project (ZCode only) | [z-project-init](harness/zcode/skills/z-project-init/SKILL.md) |
| Shortening copy | [antislop-copy](copy/antislop-copy/SKILL.md) |
| Cutting code comments | [code-comments](coding/code-comments/SKILL.md) |
| Writing better tests | [test-quality-guardrails](coding/test-quality-guardrails/SKILL.md), [test-quality-tdd-agents](coding/test-quality-tdd-agents/SKILL.md), [test-quality-audit](coding/test-quality-audit/SKILL.md) |
| Making Rust faster | [rust-superopt](languages/rust/rust-superopt/SKILL.md), [rust-simd-crates](languages/rust/rust-simd-crates/SKILL.md), [rust-simd-kernels](languages/rust/rust-simd-kernels/SKILL.md), [rust-parallel-cache](languages/rust/rust-parallel-cache/SKILL.md), [rust-fast-architecture](languages/rust/rust-fast-architecture/SKILL.md), [rust-string-perf](languages/rust/rust-string-perf/SKILL.md), [rust-succinct-structures](languages/rust/rust-succinct-structures/SKILL.md), [rust-service-comms](languages/rust/rust-service-comms/SKILL.md), [rust-embedded-storage](languages/rust/rust-embedded-storage/SKILL.md) |
| Translating apps | [rust-i18n](languages/rust/rust-i18n/SKILL.md), [sveltekit-paraglide](languages/typescript/sveltekit-paraglide/SKILL.md), [astro-i18n](languages/typescript/astro-i18n/SKILL.md), [flutter-slang](languages/dart/flutter-slang/SKILL.md) |
| Building Native Shell apps | [nsh-component-library](coding/nsh/nsh-component-library/SKILL.md), [nsh-lists-performance](coding/nsh/nsh-lists-performance/SKILL.md), [nsh-motion-gestures](coding/nsh/nsh-motion-gestures/SKILL.md), [nsh-forms-navigation](coding/nsh/nsh-forms-navigation/SKILL.md), [nsh-testing](coding/nsh/nsh-testing/SKILL.md), [nsh-host-embedding](coding/nsh/nsh-host-embedding/SKILL.md), [nsh-signed-delivery](coding/nsh/nsh-signed-delivery/SKILL.md) |
| Writing product specs | [prd-authoring](product/prd-authoring/SKILL.md) |
| Cloning a website | [site-recon](product/site-recon/SKILL.md), [parity-testing](testing/parity-testing/SKILL.md) |
| Auditing a website | [web-spec-audit](web-spec/web-spec-audit/SKILL.md) |

To contribute, read [AGENTS.md](AGENTS.md).
