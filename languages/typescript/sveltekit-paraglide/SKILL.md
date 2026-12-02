---
name: sveltekit-paraglide
description: Use when adding, using, or debugging i18n in a SvelteKit project with Paraglide JS (@inlang/paraglide-js v3 or v2), covering setup via the Svelte CLI or init, hooks and middleware wiring, messages and runtime APIs, locale strategies, and the SSR, prerender, and reload pitfalls.
---

# SvelteKit i18n with Paraglide JS

Paraglide JS is SvelteKit's official i18n integration (a Svelte CLI add-on). It is a compiler-based i18n library from inlang/opral: messages compile to tree-shakable ESM functions with full type safety and localized URLs, and it works with CSR, SSR, and SSG. This skill is the working reference for wiring it into a SvelteKit app and for the traps that break most setups.

## When to Use

- Adding i18n to a SvelteKit project, or reviewing an existing Paraglide setup.
- Choosing or debugging locale detection strategies (URL, cookie, localStorage, preferred language).
- Localized routing questions: `localizeHref`, `deLocalizeUrl`, `reroute`, `%lang%`/`%dir%` in `app.html`.
- Symptoms: no locale in server code, wrong locale after hydration, `/de` rendering the base locale, locale switching that "doesn't work", prerender or build failures around locales.

## Identity and State

- Package: `@inlang/paraglide-js`, maintained by inlang/opral, MIT licensed. Latest published version: 3.1.0; last 2.x: 2.29.3 (npm registry, checked 2026-11-05).
- v2 and later supersede the deprecated `@inlang/paraglide-sveltekit` adapter (last version 0.16.1). The npm deprecation notice says to use the `paraglide-js` package directly with v2 or above because "the sveltekit adapter is not needed anymore". Do not install the adapter for new work.
- SvelteKit 3 is the current major and what `sv create` scaffolds. It removed the built-in `$lib` alias (without an explicit `alias`, the build fails with `module_removed_lib`) in favor of `#lib` subpath imports with file extensions, and it rejects `svelte.config.js` (`config_file_unsupported`); options go in `sveltekit({ ... })` in the Vite config. This guide uses the Kit 3 forms. On SvelteKit 2, use `$lib/paraglide/...` and `svelte.config.js`. The upstream Paraglide guide still shows `$lib`, so do not copy its imports into a Kit 3 project.
- The compiler emits `messages.js`, `runtime.js`, `server.js`, and `registry.js` into the configured `outdir`. Treat that directory as build output: edit translation files, never generated code.
- v3's Vite plugin defaults to `outputStructure: "virtual-modules"`: no `messages/` directory, with messages served by Vite and typed through `messages.virtual.d.ts`. Vitest and Storybook must load the plugin too; standalone Node scripts and deep message imports need `outputStructure: "message-modules"`. v2 and the v3 CLI write physical `messages/` files.
- v3 removed `additionalFiles` and `experimentalMiddlewareLocaleSplitting`. Its replacement, `experimentalPerLocaleBuild`, does not work with SvelteKit: the backend fails because Kit owns its Vite build.

## Setup

- Svelte CLI (recommended): `npx sv add paraglide`. It adds the inlang project settings, the Paraglide Vite plugin, SvelteKit `handle` and `reroute` hooks, `%paraglide.lang%`/`%paraglide.dir%` attributes in `app.html` (its hook replaces those exact strings), a hidden list of locale links in the root layout, an updated `.gitignore`, and an optional demo page. Pass options with `npx sv add paraglide="languageTags:en,es+demo:no"`; add `--no-install` to skip the package-manager prompt.
- After `sv add` (checked on sv 1.3.0), make two changes. It pins `@inlang/paraglide-js` to `^2.18.2`, which installs 2.x, so run `npm i -D @inlang/paraglide-js@latest` for v3. It also sets no `strategy`, so the cookie-based default applies and `/de` renders the base locale; add the `strategy` shown below for localized URLs.
- Manually: `npx @inlang/paraglide-js@latest init`. Default paths are `./project.inlang` and `./src/paraglide`; change them with `--project` and `--outdir`. Init creates the project and message files, adds the Vite plugin and dev dependencies, and compiles. It does not install dependencies (run `npm install`), set a `strategy`, or touch hooks or `app.html`, so the SvelteKit Wiring below is still required. Unattended runs use `--yes`, plus `--allow-dirty` when the git tree has uncommitted changes.

Locales and message files. The `modules` and `plugin.inlang.messageFormat` keys are required: without them the compiler reads no messages and `m.greeting` does not exist.

`project.inlang/settings.json`:

```json
{
	"$schema": "https://inlang.com/schema/project-settings",
	"baseLocale": "en",
	"locales": ["en", "de", "fr"],
	"modules": [
		"https://cdn.jsdelivr.net/npm/@inlang/plugin-message-format@4/dist/index.js",
		"https://cdn.jsdelivr.net/npm/@inlang/plugin-m-function-matcher@2/dist/index.js"
	],
	"plugin.inlang.messageFormat": {
		"pathPattern": "./messages/{locale}.json"
	}
}
```

`messages/en.json`:

```json
{ "greeting": "Hello {name}!" }
```

`messages/de.json`:

```json
{ "greeting": "Hallo {name}!" }
```

These files are strict JSON; a `//` comment fails the compile.

Vite plugin. This guide uses `outdir: './src/lib/paraglide'` so the `#lib/paraglide/...` imports below resolve; the manual init default is `./src/paraglide`, so pass `--outdir ./src/lib/paraglide` to init or keep the imports and this value consistent. Keep your existing `sveltekit({ ... })` options: a bare `sveltekit()` on Kit 3 has no adapter.

```ts
// vite.config.ts
import adapter from '@sveltejs/adapter-auto';
import { sveltekit } from '@sveltejs/kit/vite';
import { defineConfig } from 'vite';
import { paraglideVitePlugin } from '@inlang/paraglide-js';

export default defineConfig({
	plugins: [
		sveltekit({ adapter: adapter() }),
		paraglideVitePlugin({
			project: './project.inlang',
			outdir: './src/lib/paraglide',
			emitTsDeclarations: true,
			strategy: ['url', 'cookie', 'baseLocale']
		})
	]
});
```

`emitTsDeclarations: true` keeps the Svelte and TypeScript language servers in sync when message keys are added or renamed while the dev server runs. v3 generates declarations directly, without TypeScript, and an explicit `false` fails the build under the default `virtual-modules` layout. On v2 it needs TypeScript 5.6 or newer.

## SvelteKit Wiring

Three files, each easy to miss:

**`src/app.html`** — set the locale and direction placeholders: `<html lang="%lang%" dir="%dir%">`. These strings must match the `replace()` calls in the hook; `sv add` uses `%paraglide.lang%` and `%paraglide.dir%` in both places.

**`src/hooks.server.ts`** — run requests through `paraglideMiddleware()` and fill the placeholders:

```ts
import type { Handle } from '@sveltejs/kit/hooks';
import { paraglideMiddleware } from '#lib/paraglide/server.js';
import { getTextDirection } from '#lib/paraglide/runtime.js';

export const handle: Handle = ({ event, resolve }) =>
	paraglideMiddleware(event.request, ({ request: localizedRequest, locale }) => {
		return resolve(
			{ ...event, request: localizedRequest },
			{
				transformPageChunk: ({ html }) =>
					html.replace('%lang%', locale).replace('%dir%', getTextDirection(locale))
			}
		);
	});
```

Pass the middleware request through a copy of the event: SvelteKit 3 makes `event.request` readonly, so assigning to it is not supported. The hook types above are SvelteKit 3; on SvelteKit 2, import `Handle` (and `Reroute` below) from `@sveltejs/kit`.

**`src/hooks.ts`** — map localized URLs back to canonical routes. This must be exported from `src/hooks.ts`, not `src/hooks.server.ts`:

```ts
import type { Reroute } from '@sveltejs/kit/hooks';
import { deLocalizeUrl } from '#lib/paraglide/runtime.js';

export const reroute: Reroute = (request) => deLocalizeUrl(request.url).pathname;
```

## Messages and Runtime API

```js
import { m } from '#lib/paraglide/messages.js';
import {
	getLocale, setLocale, getTextDirection,
	locales, baseLocale, localizeHref, deLocalizeHref
} from '#lib/paraglide/runtime.js';

m.greeting({ name: 'World' });                     // "Hello World!"
m.greeting({ name: 'Samuel' }, { locale: 'de' });  // force a locale for one message
getLocale();                                       // current locale, e.g. "en"
setLocale('de');                                   // update strategies, then navigate/reload
localizeHref('/blog');                             // "/de/blog" when the current locale is "de"
deLocalizeHref('/de/about');                       // "/about"
```

- Message functions are fully typed (keys and parameters). Message text can be typed as `LocalizedString` to distinguish translated strings from plain strings at compile time.
- `getLocale()` resolves through the configured strategies; in SSR it reads the request-scoped locale that `paraglideMiddleware()` stores in AsyncLocalStorage.
- `setLocale()` updates the configured strategies and then performs a full document navigation, or reloads the current document, so document-level state such as `<html lang>` stays consistent.
- `localizeHref`/`deLocalizeHref` are the client UI helpers (relative paths in, relative out); `localizeUrl`/`deLocalizeUrl` are their server-side, URL-object equivalents.
- `locales` and `baseLocale` are exported runtime constants; `getTextDirection(locale?)` returns `"ltr"` or `"rtl"` for a locale or the current one.
- `paraglideMiddleware()` accepts `effectiveRequestUrl` (behind proxies) and handles locale detection, redirects, URL de-localization, and request isolation; it does not define routes or intercept links.

## Locale Strategies

Built-in strategies: `cookie`, `localStorage`, `preferredLanguage`, `url`, `baseLocale`, `globalVariable`. Custom strategies are named `custom-<name>` and registered with `defineCustomClientStrategy()` / `defineCustomServerStrategy()`.

Ordering semantics: strategies are evaluated in order and the first one that returns a locale wins. The array is a fallback chain, not a set of preferences. Strategies that always resolve — `url` with the default wildcard pattern, `baseLocale` — belong last, because they prevent every later strategy from running.

- `url` matches via `urlPatterns` (URLPattern). Without explicit patterns, a default wildcard `/:path(.*)?` matches every path, so unprefixed paths resolve to the base locale.
- `preferredLanguage` reads `navigator.languages` on the client and the `Accept-Language` header on the server (exact matches first, then base language codes).
- `localStorage` is browser-only: on the server it is skipped and evaluation falls through to the next strategy.
- `globalVariable` is for tests and quick starts; it can cause cross-request issues on the server and does not persist across reloads.
- `cookie` reads and writes the locale cookie. For a persisted choice to affect server-rendered requests, it must come before `url`. With `["url", "cookie", "baseLocale"]` the default `url` pattern always matches, so `/` with `PARAGLIDE_LOCALE=de` still renders the base locale; with `["cookie", "url", "baseLocale"]` the same request redirects (307) to `/de/`.
- `routeStrategies` overrides strategies per route; rules are checked in declaration order, first match wins, and `exclude: true` skips i18n middleware behavior for the route (useful for `/api/*` and unprefixed private routes).
- The compiler default strategy is `["cookie", "globalVariable", "baseLocale"]`; the SvelteKit guide's recipe for localized URLs is `["url", "cookie", "baseLocale"]`.

## Minimal End-to-End Example

With the `vite.config.ts`, `settings.json`, and message files above, plus the `handle` and `reroute` hooks:

```svelte
<!-- src/routes/+page.svelte -->
<script>
	import { page } from '$app/state';
	import { m } from '#lib/paraglide/messages.js';
	import { localizeHref, locales } from '#lib/paraglide/runtime.js';
</script>

<h1>{m.greeting({ name: 'World' })}</h1>

<nav aria-label="Languages">
	{#each locales as locale}
		<a href={localizeHref(page.url.pathname, { locale })} data-sveltekit-reload>{locale}</a>
	{/each}
</nav>
```

The `url` strategy and the hooks make `/de/...` URLs work; `data-sveltekit-reload` forces each cross-locale link to be a full page load so the localized URL, the server-rendered document, and the runtime locale stay in sync.

## Pitfalls

1. Strategy order is precedence, not preference. In `["preferredLanguage", "localStorage", "url", "baseLocale"]`, the browser language always wins and a manual selection never takes effect; put `localStorage` (and `cookie` where relevant) first if the stored choice must win. Read the array as "first match wins".

2. SSR cannot read `localStorage`. The first document request runs on the server, so a strategy like `["localStorage", "preferredLanguage", "url", "baseLocale"]` falls through to `preferredLanguage` or `url` and can redirect to a locale that differs from the hydrated client locale. If a stored override must affect the first request, add a server-visible strategy: `["localStorage", "cookie", "preferredLanguage", "url", "baseLocale"]`.

3. Prerendering and hydration. For SSG, add `export const prerender = true` to the root layout and link to every locale variant, with a locale switcher or the hidden list `sv add` writes; SvelteKit crawls anchor tags at build time, so without those links only base-locale pages are generated. Mark links that cross locales with `data-sveltekit-reload`, otherwise a client-side navigation leaves the server-rendered document and the runtime locale out of sync. With `@sveltejs/adapter-static` in SPA fallback mode, set `paths: { relative: false }` to avoid locale-prefixed 404s for assets; it goes in `sveltekit({ ... })` on Kit 3 and under `kit` in `svelte.config.js` on Kit 2.

4. `setLocale()` navigates or reloads; it is not a reactive re-render. A plain `localizeHref()` link switch does not take effect under client-side routing; use `setLocale()` or `data-sveltekit-reload`. `setLocale(locale, { reload: false })` is a narrow client-only escape hatch for a fully client-rendered surface that owns its complete reactive shell; it does not update the URL, `<html lang>`, or metadata, and is wrong for SSR, SSG, or hydrated documents and for routes whose strategy includes `url`.

5. Keep message files in version control, not the output. Translations are version-controlled files (`messages/en.json`, `messages/de.json`, and `project.inlang/settings.json`). The generated `outdir` emits its own `.gitignore` by default (`emitGitIgnore: true`); never commit or hand-edit generated files, because every compile overwrites them.

6. Messages need a request context. Calling `m.*` on the server outside a `load` function, hook, or the middleware callback can throw "No locale found" or resolve the wrong locale. Keep AsyncLocalStorage enabled (the default) so concurrent requests get isolated locales, and only disable it for runtimes that lack it and guarantee per-request isolation.

7. Locale switching via links inside client-side routing is a documented failure mode. If a link built with `localizeHref()` does not change the language, the fix is `setLocale()` or a reloading link (`data-sveltekit-reload` in SvelteKit), not more localization code.

8. `svelte-check` on a fresh Kit 3 project reports `Cannot find name 'async_hooks'` in the generated `server.js` (seen on Paraglide 2.29.3 and 3.1.0). Run `npm i -D @types/node`. Do not add `"types": ["node"]` to `tsconfig.json`: Kit 3 flags a `types` list that omits `$app/types`.

## Grounded in

All facts above are drawn from the following sources (fetched 2026-11-05) and from running the setup on scratch projects: SvelteKit 3.1.1 with Paraglide 3.1.0 and 2.29.3 through sv 1.3.0, and SvelteKit 2.70.3 with Paraglide 3.1.0 (build, `svelte-check`, preview requests), plus browser locale switching on SvelteKit 3.1.1 with Paraglide 3.1.0.

- Paraglide JS SvelteKit guide — https://paraglidejs.com/sveltekit
- Paraglide JS Strategy guide — https://paraglidejs.com/strategy
- Paraglide JS Runtime reference — https://paraglidejs.com/runtime
- Paraglide JS Basics (messages, `m.*`, `getLocale`/`setLocale`, `localizeHref`) — https://paraglidejs.com/basics
- Paraglide JS Compiler Options (defaults, `emitTsDeclarations`, `routeStrategies`, `strategy` default) — https://paraglidejs.com/compiler-options
- Paraglide JS Middleware guide (AsyncLocalStorage, redirects, `effectiveRequestUrl`) — https://paraglidejs.com/middleware
- Paraglide JS Errors page ("No locale found", locale switching via links) — https://paraglidejs.com/errors
- Paraglide JS Compiling Messages guide (`outputStructure`, per-locale builds and SvelteKit, v3 migration) — https://paraglidejs.com/compiling-messages
- Paraglide JS virtual messages doc (`virtual-modules` output, Vitest/Storybook, standalone scripts) — https://github.com/opral/paraglide-js/blob/main/docs/virtual-messages.md
- Paraglide JS Changelog (3.0.0 and 3.1.0, versions) — https://paraglidejs.com/changelog
- Paraglide JS GitHub repository (inlang/opral; version-controlled translation files) — https://github.com/opral/paraglide-js
- Paraglide JS issue #539 (`async_hooks` error from `svelte-check`) — https://github.com/opral/paraglide-js/issues/539
- npm registry metadata for the current versions (3.1.0, 2.29.3) — https://registry.npmjs.org/@inlang/paraglide-js
- npm deprecation notice for `@inlang/paraglide-sveltekit` (0.16.1, adapter no longer needed) — https://www.npmjs.com/package/@inlang/paraglide-sveltekit
- Svelte CLI `paraglide` add-on docs (`sv add paraglide`, what it generates, options) — https://svelte.dev/docs/cli/paraglide
- Svelte CLI `paraglide` add-on source (version pin, `%paraglide.lang%` placeholders, no `strategy`) — https://github.com/sveltejs/cli/blob/main/packages/sv/src/addons/paraglide.ts
- SvelteKit 3 migration guide (`$lib` to `#lib`, `svelte.config.js` removal) — https://svelte.dev/docs/kit/migrating-to-sveltekit-3
