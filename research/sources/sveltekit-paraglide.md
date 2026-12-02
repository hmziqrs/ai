# sveltekit-paraglide — Sources & Verification

## Verification notes
- Checked 2026-11-05: `@inlang/paraglide-js` 3.1.0 (last 2.x: 2.29.3), `@inlang/paraglide-sveltekit` 0.16.1 (deprecated).
- Tested on SvelteKit 3.1.1 with Paraglide 3.1.0 and 2.29.3 via `sv` 1.3.0, and SvelteKit 2.70.3 with Paraglide 3.1.0 (build, `svelte-check`, preview requests, browser locale switching).

## URLs
- Paraglide JS SvelteKit guide: https://paraglidejs.com/sveltekit
- Paraglide JS Strategy guide: https://paraglidejs.com/strategy
- Paraglide JS Runtime reference: https://paraglidejs.com/runtime
- Paraglide JS Basics: https://paraglidejs.com/basics
- Paraglide JS Compiler Options: https://paraglidejs.com/compiler-options
- Paraglide JS Middleware guide: https://paraglidejs.com/middleware
- Paraglide JS Errors page: https://paraglidejs.com/errors
- Paraglide JS Compiling Messages guide: https://paraglidejs.com/compiling-messages
- Paraglide JS virtual messages doc: https://github.com/opral/paraglide-js/blob/main/docs/virtual-messages.md
- Paraglide JS Changelog: https://paraglidejs.com/changelog
- Paraglide JS GitHub repo: https://github.com/opral/paraglide-js
- Paraglide JS issue #539 (`async_hooks` error): https://github.com/opral/paraglide-js/issues/539
- npm `@inlang/paraglide-js`: https://registry.npmjs.org/@inlang/paraglide-js
- npm `@inlang/paraglide-sveltekit`: https://www.npmjs.com/package/@inlang/paraglide-sveltekit
- Svelte CLI `paraglide` add-on docs: https://svelte.dev/docs/cli/paraglide
- Svelte CLI `paraglide` add-on source: https://github.com/sveltejs/cli/blob/main/packages/sv/src/addons/paraglide.ts
- SvelteKit 3 migration guide: https://svelte.dev/docs/kit/migrating-to-sveltekit-3
- `project.inlang/settings.json` schema & CDN module URLs removed from `SKILL.md`:
  - `$schema`: https://inlang.com/schema/project-settings
  - `https://cdn.jsdelivr.net/npm/@inlang/plugin-message-format@4/dist/index.js`
  - `https://cdn.jsdelivr.net/npm/@inlang/plugin-m-function-matcher@2/dist/index.js`
