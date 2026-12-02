---
name: astro-i18n
description: Internationalize Astro sites with built-in i18n routing, astro:i18n helpers, per-locale content collections, UI-string dictionaries, Paraglide JS, and hreflang/URL rules. Use when adding or debugging multi-language routing or translated content in Astro.
---

# Astro internationalization

Configure `locales` and `defaultLocale` in `astro.config.mjs`, organize pages under `src/pages/[locale]/`, and use `astro:i18n` helpers to build localized URLs. Prefer built-in routing over hand-rolled middleware; add `@inlang/paraglide-js` only when you need typed message keys or translated URL patterns.

## Configuration & Routing

```js
// astro.config.mjs
import { defineConfig } from "astro/config";
export default defineConfig({
  i18n: {
    locales: ["es", "en", "pt-br", "fr"], // or { path: "french", codes: ["fr", "fr-BR"] }
    defaultLocale: "en",
    fallback: { "pt-br": "es", fr: "en" }, // defaultLocale cannot be a key
    routing: {
      prefixDefaultLocale: false,     // false: default at /, true: all prefixed (/ returns 404 unless redirectToDefaultLocale)
      redirectToDefaultLocale: false, // v6+ default is false (was true in v5); true requires prefixDefaultLocale: true & src/pages/index.astro
      fallbackType: "redirect",       // "redirect" | "rewrite"
    },
  },
});
```

- `routing: "manual"` disables Astro's built-in i18n middleware (forbids other `routing.*` options).
- **Custom locale paths**: `locales: [{ path: "french", codes: ["fr", "fr-BR"] }]`. Folders, `defaultLocale`, `fallback`, and `domains` use `path` (`"french"`); `astro:i18n` helpers take a `code` (`getRelativeLocaleUrl("fr", "about")` -> `/french/about/`, `"french"` throws `MissingLocale`). Works with static/prerendered output and needs no `site`.
- **Domains**: `domains: { fr: "<fr-domain>" }` requires `site`, `output: "server"`, and no prerendered routes. Behind a proxy, set `security.allowedDomains` or `X-Forwarded-Host`/`X-Forwarded-Proto` are ignored.
- **Page locals**: `Astro.currentLocale` (from URL, defaults to `defaultLocale`); `Astro.preferredLocale` / `Astro.preferredLocaleList` (on-demand SSR only, matched against `Accept-Language`; `[]` when header missing).

## `astro:i18n` Helpers

- `getRelativeLocaleUrl(locale, path?, opts?)` / `getAbsoluteLocaleUrl(...)` (returns relative if `site` unset; `opts`: `{ prependWith, normalizeLocale }`).
- `getRelativeLocaleUrlList(path?, opts?)` / `getAbsoluteLocaleUrlList(...)`.
- `getPathByLocale("fr")` -> `"french"`; `getLocaleByPath("french")` -> `"fr"`.
- `normalizeTheLocale(locale)`, `pathHasLocale(path)`, `toCodes(locales)`, `toPaths(locales)`.
- Manual-routing only: `middleware({ fallbackType, prefixDefaultLocale, redirectToDefaultLocale })`, `redirectToDefaultLocale(ctx, status?)`, `redirectToFallback(ctx, res)`, `notFound(ctx, res?)`, `requestHasLocale(ctx)`.

## Content Collections (Content Layer)

Place one folder per locale (`src/content/blog/en/post-1.md`). Astro 6+ requires a Content Layer loader (`glob()`), which lowercases IDs (`pt-BR` -> `pt-br/post-1`)—use lowercase locale names or normalize before comparing with `Astro.currentLocale`:

```ts
// src/content.config.ts
import { defineCollection } from "astro:content";
import { glob } from "astro/loaders";
export const collections = {
  blog: defineCollection({ loader: glob({ pattern: "**/*.{md,mdx}", base: "./src/content/blog" }) }),
};
```

In `src/pages/[lang]/blog/[...slug].astro`, split `page.id.split("/")` into `[lang, ...slug]` inside `getStaticPaths()`, and render via `const { Content } = await render(Astro.props)`. Query single entries with `getEntry("blog", `${lang}/${slug}`)`.

## UI Strings & Paraglide JS

- **Small sites**: keep `src/i18n/ui.ts` (`languages`, `defaultLang`, `ui` map) + `src/i18n/utils.ts` (`getLangFromUrl`, `useTranslations(lang)` falling back to `defaultLang`). Set `<html lang={lang}>`.
- **Large sites / typed messages**: use `@inlang/paraglide-js` (`npx @inlang/paraglide-js@latest init --yes`). Avoid `@inlang/paraglide-astro` (deprecated), `astro-i18next`, and `astro-i18n` (unmaintained).
  - Register `paraglideVitePlugin({ project: "./project.inlang", outdir: "./src/paraglide", emitTsDeclarations: true, strategy: ["url", "cookie", "baseLocale"] })` in `vite.plugins` (without `"url"` in `strategy`, `/de/about` 404s).
  - **SSR**: `output: "server"` + `paraglideMiddleware(ctx.request, ({ request }) => next(request))` in `src/middleware.ts`. Keep `AsyncLocalStorage` enabled on Node-compat edge runtimes.
  - **Static**: do NOT use `paraglideMiddleware()`; set `strategy: ["url", "cookie", "globalVariable", "baseLocale"]` and call `setLocale(assertIsLocale(ctx.currentLocale ?? baseLocale))` in middleware.

## Middleware & SEO

- **Middleware ordering**: Astro's i18n middleware awaits your middleware/route `Response` before running redirects/fallbacks. With `routing: "manual"`, compose `sequence()` with `middleware()` from `astro:i18n`:

```js
// src/middleware.js (requires routing: "manual" in astro.config.mjs)
import { defineMiddleware, sequence } from "astro:middleware";
import { middleware } from "astro:i18n";

const userMiddleware = defineMiddleware(async (ctx, next) => next());

export const onRequest = sequence(
  userMiddleware,
  middleware({ prefixDefaultLocale: true, redirectToDefaultLocale: false, fallbackType: "redirect" }),
);
```

- **Astro 7 `src/fetch.ts` / `astro/hono`**: `src/fetch.ts` replaces the built-in pipeline, so i18n post-processing runs only if you call `astro()` from `astro/fetch` or end with `return i18n(state, response)`. With `astro/hono`, Astro's published Hono example mounts `pages()` before `i18n()`, though adapter middleware ordering varies by version—verify against your installed Astro/Hono adapter with `curl -i` on unprefixed and fallback routes.
- **SEO / `hreflang`**: emit bidirectional `<link rel="alternate" hreflang="...">` for every locale (including self) + `x-default` using fully-qualified URLs (`<origin>/de/about`, not `/de/about`). With Paraglide's `generateStaticLocalizedUrls()`, pass your production origin (it defaults to `localhost`). Avoid `Accept-Language` auto-redirects; Googlebot crawls without that header.

## Pitfalls

- **`prefixDefaultLocale: true`**: unprefixed routes 404 even with `fallback`; set `redirectToDefaultLocale: true` + `src/pages/index.astro` to redirect `/`.
- **v5 -> v6 upgrade**: `redirectToDefaultLocale` changed default from `true` to `false`; set both flags explicitly.
- **Custom path vs code**: folders use `path`, `astro:i18n` helpers take `code`; `getAbsoluteLocaleUrl()` silently returns a relative path if `site` is unset.
- **On-demand SSR fallback bug (observed on affected Astro 6/7 releases)**: fallback routes on on-demand pages can return `302` with page body and no `Location` header; verify production builds with `curl -i` (prerendered pages unaffected).
- **Paraglide v3**: removed `additionalFiles` and `experimentalMiddlewareLocaleSplitting`; defaults to `outputStructure: "virtual-modules"` (use `"message-modules"` for standalone Node scripts).
