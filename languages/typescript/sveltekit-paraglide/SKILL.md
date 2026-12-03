---
name: sveltekit-paraglide
description: "Localize SvelteKit apps with Paraglide JS (@inlang/paraglide-js v3/v2): setup via sv add or init, hooks and middleware wiring, messages and runtime APIs, locale strategies, and SSR, prerender, and reload pitfalls."
---

# SvelteKit i18n with Paraglide JS

Paraglide JS (`@inlang/paraglide-js`) compiles JSON messages into tree-shakable, type-safe ESM functions with localized URLs for CSR, SSR, and SSG. Do not install the deprecated `@inlang/paraglide-sveltekit` adapter.

- **SvelteKit 3 vs 2**: Kit 3 uses explicit subpath imports. Add `"imports": { "#lib/*": "./src/lib/*" }` to `package.json` and include file extensions. Vite config takes `sveltekit({ ... })` options. Examples below use Kit 3. For Kit 2 use `$lib/...` and import hook types from `@sveltejs/kit`.
- **`outputStructure`**: Paraglide 3.2.2 defaults to `"virtual-modules"` in Vite dev and build, including Vitest with the Vite plugin. The standalone CLI defaults to `"message-modules"`. Check the installed version or set the mode explicitly. For a Node consumer outside Vite, run `paraglide-js compile --project ./project.inlang --outdir ./generated/paraglide` and import from that directory's `messages.js`, or set `outputStructure: "message-modules"` in the Vite plugin.
- **Removed and experimental options**: v3 removed `additionalFiles` and `experimentalMiddlewareLocaleSplitting`. In 3.2.2, SvelteKit owns the Vite build hooks that `experimentalPerLocaleBuild` needs. Leave it disabled unless the installed versions explicitly support that combination.

## Setup

- **Svelte CLI**: `npx sv add paraglide="languageTags:en,es+demo:no"`. Afterward: (1) run `npm i -D @inlang/paraglide-js@latest` (in case `sv` pins an older version), and (2) add `strategy: ['url', 'cookie', 'baseLocale']` to `paraglideVitePlugin` if using localized URLs.
- **Manual**: `npx @inlang/paraglide-js@latest init --outdir ./src/lib/paraglide --yes`, then wire `app.html` and hooks below.

`project.inlang/settings.json` requires `baseLocale`, `locales`, `modules` (`@inlang/plugin-message-format@4` and `@inlang/plugin-m-function-matcher@2`), and `plugin.inlang.messageFormat.pathPattern` (`"./messages/{locale}.json"`). Message files (`messages/en.json`) are strict JSON (`{ "greeting": "Hello {name}!" }`, no comments).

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
			emitTsDeclarations: true, // required under virtual-modules; keeps TS/Svelte LS in sync
			strategy: ['url', 'cookie', 'baseLocale']
		})
	]
});
```

## SvelteKit Wiring

1. **`src/app.html`**: `<html lang="%lang%" dir="%dir%">` (`sv add` uses `%paraglide.lang%` / `%paraglide.dir%`—must match `replace()` calls).
2. **`src/hooks.server.ts`**: pass a shallow copy `{ ...event, request: localizedRequest }` (`event.request` is readonly in Kit 3):

```ts
import type { Handle } from '@sveltejs/kit/hooks';
import { paraglideMiddleware } from '#lib/paraglide/server.js';
import { getTextDirection } from '#lib/paraglide/runtime.js';

export const handle: Handle = ({ event, resolve }) =>
	paraglideMiddleware(event.request, ({ request: localizedRequest, locale }) =>
		resolve(
			{ ...event, request: localizedRequest },
			{ transformPageChunk: ({ html }) => html.replace('%lang%', locale).replace('%dir%', getTextDirection(locale)) }
		)
	);
```

3. **`src/hooks.ts`** (must be `hooks.ts`, not `hooks.server.ts`):

```ts
import type { Reroute } from '@sveltejs/kit/hooks';
import { deLocalizeUrl } from '#lib/paraglide/runtime.js';

export const reroute: Reroute = ({ url }) => deLocalizeUrl(url).pathname;
```

When combining server hooks, put the Paraglide handle before hooks that read the active locale. Keep the original URL available for locale negotiation and let `reroute` select the internal route pathname.

## Standalone Node Consumer

Compile physical ESM in a separate directory so Vite's generated imports cannot leak into a script or overwrite its output. Pin the supported package versions in the lockfile and run the repository's locked install in CI.

```json
{
  "scripts": {
    "locale:report": "paraglide-js compile --project ./project.inlang --outdir ./generated/paraglide --output-structure message-modules && node ./scripts/locale-report.mjs"
  }
}
```

```js
// scripts/locale-report.mjs
import { m } from '../generated/paraglide/messages.js';

console.log(m.greeting({ name: 'Reader' }, { locale: 'de' }));
```

This example assumes the catalog defines `greeting` and includes `de`. Prefer explicit per-call locale in scripts and shared code outside request handling. Use the workspace's ESM configuration and keep both generated directories disposable.

## Messages, Runtime & Locale Strategies

```ts
import { m } from '#lib/paraglide/messages.js';
import { getLocale, setLocale, localizeHref, deLocalizeHref, locales, baseLocale } from '#lib/paraglide/runtime.js';

m.greeting({ name: 'World' });
m.greeting({ name: 'Samuel' }, { locale: 'de' });
setLocale('de');                     // updates strategies + full document navigation/reload
localizeHref('/blog');               // "/de/blog" when active locale is "de"
deLocalizeHref('/de/about');         // "/about"
```

- Use `localizeUrl`/`deLocalizeUrl` on the server for `URL` objects; `getTextDirection(locale?)` returns `"ltr" | "rtl"`.
- **Strategies** (evaluated in order, **first match wins**): `cookie`, `localStorage` (browser-only, skipped on server), `preferredLanguage` (`navigator.languages` / `Accept-Language`), `url` (default wildcard `/:path(.*)?` always matches), `globalVariable` (unsafe for SSR), `baseLocale` (always matches).
- Compiler default is `["cookie", "globalVariable", "baseLocale"]` (`/de` renders base locale!). Use `["url", "cookie", "baseLocale"]` for URL routing, or `["cookie", "url", "baseLocale"]` if a cookie override should redirect `/` (307) to `/de/`. Use `routeStrategies` with `exclude: true` to skip middleware on `/api/*`.

## Pitfalls

- **Links don't switch locale**: client-side SvelteKit navigation won't update SSR state or `<html lang>`; add `data-sveltekit-reload` to cross-locale `<a href={localizeHref(...)}>` links or call `setLocale()`. (`setLocale(l, { reload: false })` is only for pure client-rendered shells without `url` strategy.)
- **`localStorage` + SSR mismatch**: server skips `localStorage`, so `["localStorage", "preferredLanguage", "url", "baseLocale"]` can hydrate with a different locale than SSR; include `cookie` before `preferredLanguage`/`url`.
- **SSG / prerendering**: set `export const prerender = true` in root layout and render anchor links for every locale so SvelteKit crawls them. With `@sveltejs/adapter-static` SPA fallback, set `paths: { relative: false }` in `sveltekit({ ... })`.
- **Never commit/edit `outdir`**: keep `messages/*.json` and `project.inlang/settings.json` in git; `outdir` emits `.gitignore` and is overwritten on compile.
- **Server `"No locale found"`**: calling `m.*` outside a hook, `load`, or middleware callback fails; keep `AsyncLocalStorage` enabled.
- **`svelte-check` `Cannot find name 'async_hooks'`**: run `npm i -D @types/node` (do not set `"types": ["node"]` in `tsconfig.json` on Kit 3, or `$app/types` breaks).
- **Dev/test vs production builds**: verify locale routing and message compilation with a production build, especially when tests read files from the generated directory.
- **Verification**: in a clean checkout, prove the Node consumer works before Vite starts, then run type checks and the production build. In an on-demand preview, send overlapping requests for different locales to the same process. Vary cookies or paths according to the configured strategy and assert each response's localized message, `<html lang>`, and direction independently. Follow a cross-locale link and check that destination URL, rendered locale, and document metadata agree after the full load. Add an RTL locale to the fixture when testing direction. Mark proposed checks and observed results separately.
