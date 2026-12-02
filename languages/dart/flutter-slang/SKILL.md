---
name: flutter-slang
description: Reference for localizing Flutter apps with slang v4 code generation (JSON messages compiled to type-safe Dart, context.t, AppLocale, locale switching and persistence, generated-code drift checks), with the official gen-l10n/ARB workflow as the alternative; use when adding, wiring, or debugging translations in a Flutter project.
---

# Flutter localization with slang

slang v4 compiles JSON/YAML/CSV/ARB message sources into type-safe Dart via
`build_runner` or its CLI; access is compile-time checked ("no typos or missing
arguments possible", slang README). Convention of `/Users/hmziq/os/flutter-starter`.

## When to Use

- Adding languages, keys, or parameters to a Flutter app using slang
  (`slang.yaml` / `build.yaml` + `lib/i18n/*.i18n.json` + committed `*.g.dart`).
- Wiring locale resolution, persistence, and live switching (`LocaleSettings`,
  `AppLocale`, `TranslationProvider`), or diagnosing generated drift.
- Choosing between slang and the official `flutter_localizations` + `intl`
  `gen-l10n` workflow.

## Identity and State (as of 2026-10-19)

- Re-verified 2026-11-05: `slang` 4.19.2 (published 2026-09-12), `slang_flutter`
  4.19.0, and `slang_build_runner` 4.19.0 are still latest; the starter pins
  `^4.18.0` for all three (`@:.sibling` links need 4.19.0).
- `slang_build_runner` 4.19.0 caps `build <5.0.0` and `build_runner` 2.17+
  requires `build` 5, so `^2.15.1` resolves to 2.16.2 and `^2.17.0` fails
  version solving.
- Sources are JSON by convention (`<locale>.i18n.json`); lookups compile
  to native Dart calls with zero runtime parsing (slang README).
- Contrast: the official workflow generates `AppLocalizations` from ARB bundles
  via `gen-l10n` + `flutter_localizations`/`intl`; slang migrates from ARB too,
  but its README notes ARB cannot express lists or maps (fixed `braces` mode).

## Setup

pubspec.yaml (starter):

```yaml
dependencies:
  slang: ^4.18.0
  slang_flutter: ^4.18.0        # Flutter integration (context.t, TranslationProvider)
dev_dependencies:
  build_runner: ^2.15.1
  slang_build_runner: ^4.18.0   # only for build_runner generation
```

`slang.yaml` at the project root (CLI configuration; starter values plus
`timestamp`, which the starter's file omits):

```yaml
base_locale: en                 # default: en
fallback_strategy: base_locale  # none | base_locale | base_locale_empty_string; default: none
input_directory: lib/i18n
input_file_pattern: .i18n.json  # default; .json/.yaml/.csv/.arb supported
output_directory: lib/i18n
output_file_name: translations.g.dart
lazy: false                     # default: true (lazy-load secondary locales where supported)
timestamp: false                # without this, `dart run slang` differs from the build.yaml output
```

`build.yaml` builder options. build_runner reads only this file; the CLI stops at
whichever of the two files it lists first (unsorted directory listing, slang
`readConfigFromFileSystem`), so keep them in sync:

```yaml
targets:
  $default:
    builders:
      slang_build_runner:
        options:
          base_locale: en
          fallback_strategy: base_locale
          input_directory: lib/i18n
          input_file_pattern: .i18n.json
          output_directory: lib/i18n
          output_file_name: translations.g.dart
          lazy: false
          locale_handling: true     # generate t, context.t, LocaleSettings (default: true)
          flutter_integration: true # generate Flutter features (default: true)
          timestamp: false          # omit the "Built on" header for deterministic output
```

`timestamp: false` stops header drift; for `Asset already exists`, see Regeneration
and Checks.

## Message Sources

One file per locale under `lib/i18n/` (shape of the starter's `en.i18n.json`, with
the plural modifier corrected):

```json
{
  "home": {
    "greeting": "Welcome, $name",
    "attemptsRemaining(param=count)": {
      "one": "1 attempt remaining",
      "other": "$count attempts remaining"
    }
  }
}
```

- Parameters: Dart interpolation (`$name`) by default; switch to `braces` or
  `double_braces` via `string_interpolation`.
- Pluralization: plural keywords (`zero`/`one`/`two`/`few`/`many`/`other`) mark
  a cardinal; `(ordinal)` selects ordinals; `(param=appleCount)` renames the
  default `n`. A bare `(count)` is not a modifier: the starter's
  `attemptsRemaining(count)` generates `({required num n, required Object count})`,
  so callers must pass both. The starter's Arabic file defines all six CLDR
  categories.
- `(rich)` makes parameters accept `TextSpan`s/builders. Links: `@:absolute.path`,
  `@:.sibling`, escaped `@:{fields.name}`. Contexts/enums:
  `greet(context=GenderContext)` generates the enum, or `imports:` +
  `generate_enum: false` reuses one (modifiers combine, e.g. `apple(plural, rich)`).

## Generated Code and Access

Generation emits a committed `lib/i18n/translations.g.dart` plus per-locale
tables (`translations_en.g.dart`, `_ar`, `_zh_Hans` in the starter):

```dart
// Global accessor: does NOT rebuild on locale change (generated doc comment).
String a = t.home.greeting(name: 'Tom');

// Provider access: rebuilds listeners on locale change.
// Wrap the app: TranslationProvider(child: MyApp()), then in build():
final translations = Translations.of(context); // or context.t
String b = translations.home.attemptsRemaining(count: 3);
```

- `AppLocale` is a generated enum (`en`, `ar`, `zhHans`) with `.flutterLocale`,
  `.languageTag`, and `.translations` members.
- `LocaleSettings.setLocale(AppLocale)`, `setLocaleRaw(String)`, and
  `useDeviceLocale()` (Flutter only; listens to device changes, while the two
  setters turn that listener off by default); generated code also exposes
  `setLocaleSync` / `useDeviceLocaleSync` and `getLocaleStream()`.
- `AppLocaleUtils.supportedLocales` for `MaterialApp`; `findDeviceLocale()` returns
  the device's `AppLocale` (slang_flutter README).

## Locale Switching End to End

- Startup (starter `lib/bootstrap.dart`), after
  `WidgetsFlutterBinding.ensureInitialized()`: persisted `localeOverride` ->
  `await LocaleSettings.setLocale(locale)`, else `useDeviceLocale()` (non-fatal).
- Persistence: `SettingsRepository` stores `localization.locale` as
  `locale.languageTag` (`null` = follow system); Riverpod `SettingsController.setLocale`
  applies and persists optimistically, rolling back both on failure.
- Live switching: `TranslationProvider` listens to `LocaleSettings`, so
  `context.t` / `Translations.of(context)` rebuild. `MaterialApp` takes
  `locale: TranslationProvider.of(context).flutterLocale` and
  `supportedLocales: AppLocaleUtils.supportedLocales` plus delegates (README:
  `GlobalMaterialLocalizations.delegates`, which needs a direct
  `flutter_localizations` SDK dependency; starter: ForUI's).
- iOS/macOS: list each locale under `CFBundleLocalizations` in `Info.plist`, or run
  `dart run slang configure` after adding a language (README Step 4b).
- RTL (Arabic): Flutter adapts layout per locale; the starter commits Noto Sans
  Arabic for glyphs and golden pixels, so check mirrored RTL baselines.

## Regeneration and Checks

- Dev or checkout/CI: `dart run slang`, which overwrites committed output directly.
  `dart run slang && git diff --exit-code` is the simplest drift gate from a clean
  tree (needs `timestamp: false` in the config the CLI reads).
- build_runner: `dart run build_runner build`. The `--delete-conflicting-outputs` / `-d`
  flags in the slang READMEs are removed options, ignored with a warning.
- With committed output and a cold cache (fresh checkout, no `.dart_tool/build`), the
  default builder fails with `Asset already exists`, even after `build_runner clean`
  and under `--only-check`. Delete the output first, as `just gen` does, or switch to
  the `legacy` builder (README FAQ).
- Starter `just gen` cleans, deletes the output, and regenerates; `just gen-check` adds
  `git diff --exit-code`, a local gate against stale or hand-edited output (no starter
  CI workflow runs it, and it fails on any uncommitted change).
- `dart run slang analyze` writes `_missing_translations.json` and
  `_unused_translations.json` to the input directory; `--full` also scans source code
  for unused keys. `--exit-if-changed` exits 1 only when a report already on disk would
  change, so a checkout without committed reports passes even with missing keys. Missing
  translations only occur when `fallback_strategy` is not `none`.

## Testing

- README: a test that builds a translation (proves compilation), plus a check
  that every `AppLocale.languageCode` is in `kMaterialSupportedLanguages`. Generated
  `build()` returns a `Future`, unlike the README's sample, so `await` it or use
  `buildSync()`.
- Goldens per locale: the starter pins locale (`en`/`ar`/`zhHans`), viewport,
  brightness, and text scale, comparing exact pixels only on pinned macOS.

## Official gen-l10n Alternative

Use `flutter_localizations` + `intl` and ARB when no third-party generator is wanted:

```yaml
# pubspec.yaml
dependencies:
  flutter:
    sdk: flutter
  flutter_localizations:
    sdk: flutter
  intl: any
flutter:
  generate: true
```

```yaml
# l10n.yaml
arb-dir: lib/l10n
template-arb-file: app_en.arb
output-localization-file: app_localizations.dart
```

- Messages live in ARB bundles (`app_en.arb` template + e.g. `app_es.arb`);
  generation runs on `flutter pub get` / `flutter run` or `flutter gen-l10n`. Output
  lands in `arb-dir`, so import `l10n/app_localizations.dart`; Flutter 3.47.8 creates
  no `package:flutter_gen` synthetic package.
- Wire `AppLocalizations.delegate` (+ `GlobalMaterialLocalizations.delegates`)
  into `localizationsDelegates`, use `AppLocalizations.supportedLocales`, and read
  strings via `AppLocalizations.of(context)!.helloWorld`.
- ARB plurals/selects use ICU syntax; placeholders live in `@key` metadata. Generated
  methods are typed from it (`String hello(String userName)`; an undeclared type becomes
  `Object`), and slang's README notes ARB cannot express lists or maps.

## Pitfalls

- Never hand-edit `translations.g.dart` / `translations_*.g.dart`; edit
  `*.i18n.json` and regenerate (starter: "Regenerate, don't patch").
- Locale codes normalize: `zh-Hans.i18n.json` becomes `AppLocale.zhHans`; file
  names and enum identifiers are not the same string.
- Global `t` silently misses locale changes; use `context.t` / `Translations.of(context)`
  under `TranslationProvider` in widgets, keeping the global accessor for non-UI code.
- Stale generated output surfaces as compile-time missing keys; commit generated
  files and keep a `gen-check`-style drift gate.
- Default `fallback_strategy: none` requires every locale to define every key, or the
  generated Dart fails to compile (`dart run slang` itself still exits 0).
- A language with no built-in plural resolver does not throw, despite the README's FAQ:
  slang logs an error and uses a tolerant fallback (since 3.10.0), so call
  `LocaleSettings.setPluralResolver` for correct forms. Built-ins in 4.19.2: `ar`, `cs`,
  `de`, `en`, `es`, `fr`, `he`, `it`, `ja`, `pl`, `ru`, `sv`, `uk`, `vi` (`zh` hits the
  fallback).
- `timestamp: true` (default) rewrites the header each run. "setLocale did not
  update the UI" is usually a missing rebuild path, not a slang bug (README FAQ).

## Grounded in

- slang README/API docs v4.19.2 (2026-09-12): configuration table, getting
  started, changing locale, pluralization, links, RichText, tools/analyze, FAQ —
  https://pub.dev/packages/slang (source: https://codeberg.org/Tienisto/slang)
- slang_flutter v4.19.0: `context.t`, `Translations.of`, `useDeviceLocale`,
  `AppLocaleUtils` — https://pub.dev/packages/slang_flutter
- slang_build_runner v4.19.0: `build.yaml` options, legacy builder —
  https://pub.dev/packages/slang_build_runner
- `Asset already exists`, both open on 2026-11-05 —
  https://github.com/slang-i18n/slang/issues/351 and
  https://github.com/dart-lang/build/issues/4402
- build_runner changelog and source: removed options, `--only-check` —
  https://pub.dev/packages/build_runner/changelog
- Flutter internationalization guide: `flutter_localizations` + `intl`,
  `l10n.yaml`, ARB, `flutter gen-l10n`, `AppLocalizations.of(context)` —
  https://docs.flutter.dev/ui/internationalization
- Starter convention under `/Users/hmziq/os/flutter-starter`:
  `docs/architecture.md` plus pubspec.yaml, slang.yaml, build.yaml, lib/i18n/,
  lib/bootstrap.dart, settings, justfile, and test/goldens/.
- Generator, build_runner, analyzer, and test behaviour reproduced 2026-11-05 on
  Flutter 3.47.8 / Dart 3.13.7 with the versions above.
- Note: `slang.dev` (checked 2026-11-05) does not serve package docs (root is
  an unrelated site; `/docs` is 404); the pub.dev READMEs are canonical.
