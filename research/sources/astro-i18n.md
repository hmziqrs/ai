# astro-i18n — Sources & Verification

## Verification notes
- Verified 2026-11-05 by building and serving samples on `astro` 7.4.5 (published 2026-11-02) and `@inlang/paraglide-js` 3.1.0 (published 2026-11-04; ~1.37M weekly downloads ending 2026-11-03).
- Stale/deprecated packages checked 2026-11-05: `@inlang/paraglide-astro` 0.4.1 (deprecated 2025-03-13), `astro-i18next` 1.0.0-beta.21 (2023-03-09), `astro-i18n` 2.2.4 (2024-01-23).
- On-demand fallback 302 regression (#18473, since 6.0): reproduced on 7.4.5; fix PR #18474 merged 2026-11-04 (unpublished as of 2026-11-05).

## URLs
- Astro internationalization guide: https://docs.astro.build/en/guides/internationalization/
- `astro:i18n` module reference: https://docs.astro.build/en/reference/modules/astro-i18n/
- Configuration reference (`i18n`): https://docs.astro.build/en/reference/configuration-reference/#i18n
- Configuration reference (`security.allowedDomains`): https://docs.astro.build/en/reference/configuration-reference/#securityalloweddomains
- i18n recipe: https://docs.astro.build/en/recipes/i18n/
- Astro v6 upgrade guide: https://docs.astro.build/en/guides/upgrade-to/v6/
- Content collections API reference: https://docs.astro.build/en/reference/modules/astro-content/
- Astro routing guide (advanced routing): https://docs.astro.build/en/guides/routing/#advanced-routing
- `astro/fetch` module reference: https://docs.astro.build/en/reference/modules/astro-fetch/
- Astro issue #18473 (on-demand fallback 302): https://github.com/withastro/astro/issues/18473
- Astro PR #18474: https://github.com/withastro/astro/pull/18474
- Astro issue #18228 (Hono handler order): https://github.com/withastro/astro/issues/18228
- Paraglide JS for Astro: https://paraglidejs.com/astro
- Paraglide JS static site generation: https://paraglidejs.com/static-site-generation
- Paraglide JS i18n routing: https://paraglidejs.com/i18n-routing
- Paraglide JS changelog: https://github.com/opral/paraglide-js/blob/main/CHANGELOG.md
- npm `astro`: https://registry.npmjs.org/astro
- npm `@inlang/paraglide-js`: https://registry.npmjs.org/@inlang/paraglide-js
- npm downloads API: https://api.npmjs.org/downloads/point/last-week/@inlang/paraglide-js
- npm `@inlang/paraglide-astro`: https://registry.npmjs.org/@inlang/paraglide-astro
- npm `astro-i18next`: https://registry.npmjs.org/astro-i18next
- npm `astro-i18n`: https://registry.npmjs.org/astro-i18n
- Google Search Central — localized versions: https://developers.google.com/search/docs/specialty/international/localized-versions
- Google Search Central — multi-regional/multilingual sites: https://developers.google.com/search/docs/specialty/international/managing-multi-regional-sites
- Example URLs replaced in SKILL.md: `https://fr.example.com`, `https://example.com/de/about`, `http://localhost`
