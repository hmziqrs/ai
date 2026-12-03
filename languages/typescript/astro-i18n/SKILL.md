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
      prefixDefaultLocale: false,     // false: default at /; true: localized routes are all prefixed
      redirectToDefaultLocale: false, // v6+ default is false (was true in v5); true requires prefixDefaultLocale: true & src/pages/index.astro
      fallbackType: "redirect",       // "redirect" | "rewrite"
    },
  },
});
```

- `routing: "manual"` disables Astro's built-in i18n middleware (forbids other `routing.*` options).
- **Prefixed home on Astro 6**: use built-in `routing: { prefixDefaultLocale: true, redirectToDefaultLocale: true }` and keep both `src/pages/index.astro` and the localized destination such as `src/pages/en/index.astro`. The root file may be empty. Static output without an adapter writes a meta-refresh HTML document; the static host must configure an HTTP redirect separately if one is required. With the flag unset, the root page can serve its own content.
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
  - Register `paraglideVitePlugin({ project: "./project.inlang", outdir: "./src/paraglide", emitTsDeclarations: true, strategy: ["url", "cookie", "baseLocale"] })` in `vite.plugins`. Include `"url"` for URL-driven message lookup. Astro still needs a matching page route for each path it serves.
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

- **Response headers**: locale redirects can return immutable headers. To decorate the final response, copy its headers with `new Headers(response.headers)`, modify the copy, and return `new Response(response.body, { status: response.status, statusText: response.statusText, headers })`. Wrap downstream routing only when the middleware must see its final response. This preserves the stream, status, and `Location` without buffering. Set `Content-Language` from the language actually served on a content response. On an empty redirect, the destination can declare its own language. Static HTML can't carry deployed HTTP response headers. Use the hosting configuration for those and verify the deployed GET.
- **Astro 7 `src/fetch.ts` / `astro/hono`**: `src/fetch.ts` replaces the built-in pipeline, so i18n post-processing runs only if you call `astro()` from `astro/fetch` or end with `return i18n(state, response)`. With `astro/hono`, Astro's published Hono example mounts `pages()` before `i18n()`, though adapter middleware ordering varies by version—verify against your installed Astro/Hono adapter with `curl -i` on unprefixed and fallback routes.
- **SEO / `hreflang`**: emit one bidirectional `<link rel="alternate" hreflang="...">` per available canonical translation (including self), using fully qualified URLs. Include `x-default` when there is a default page for unmatched locales. Build the set from real translations and exclude aliases or fallback-only routes. With Paraglide's `generateStaticLocalizedUrls()`, pass your production origin (it defaults to `localhost`). Avoid `Accept-Language` auto-redirects as Googlebot typically sends no such header.

## Verify the Built Routes

Use one content key with a real translation and one that exercises fallback. Match entries by the normalized locale and full content key. Filter to configured locales, use the locale **code** for URL helpers, and parse the built HTML as a document so metadata attribute order doesn't matter.

| Check | Expected result |
|---|---|
| Build and inspect the unprefixed home output | Static meta refresh or the explicitly configured host redirect targets the canonical default-locale home. |
| Inspect the default and translated documents | Both render their own content and emit the same reciprocal set of absolute alternates, including self. |
| Inspect a locale with no translation | No alternate advertises that version. Expect 404 without a fallback, or confirm the configured redirect or rewrite in the build output. A rewrite needs the actual content language and canonical source. |
| Send an on-demand or deployed GET without following redirects | A redirect has the intended status and `Location`; a regular or rewritten document has the intended headers and body. A meta refresh can be served as HTTP 200. |

For middleware changes, test both `Response.redirect(destination)` and a regular streamed response. The copied response must retain status and headers, and the stream should be readable. Document which checks ran and identify host-dependent checks separately.

## Pitfalls

- **`prefixDefaultLocale: true`**: unprefixed routes 404 even with `fallback`; set `redirectToDefaultLocale: true` + `src/pages/index.astro` to redirect `/`.
- **v5 -> v6 upgrade**: `redirectToDefaultLocale` changed default from `true` to `false`; set both flags explicitly.
- **Custom path vs code**: folders use `path`, `astro:i18n` helpers take `code`; `getAbsoluteLocaleUrl()` silently returns a relative path if `site` is unset.
- **Fallback regressions:** some Astro 6 releases, including 6.2.0, can skip static fallback files with `file not created, response body was empty`; check both missing and genuinely translated paths. Upgrade to a release containing [the fallback-emission fix](https://github.com/withastro/astro/pull/16515) or replace the affected static fallback with explicit Astro `redirects` entries for missing translation URLs. Test on-demand fallbacks separately: a 3xx without `Location` is a failed redirect.
- **Paraglide v3**: removed `additionalFiles` and `experimentalMiddlewareLocaleSplitting`. Check the installed Vite plugin's output defaults. Use `outputStructure: "message-modules"` when a standalone Node script needs generated files on disk.
