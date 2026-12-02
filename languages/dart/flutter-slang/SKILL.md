---
name: flutter-slang
description: Localize Flutter apps with slang v4 code generation (JSON messages compiled to type-safe Dart, context.t, AppLocale, locale switching, drift checks) or the official gen-l10n/ARB workflow. Use when adding, wiring, or debugging Flutter translations.
---

# Flutter localization with slang

`slang` v4 compiles JSON/YAML/CSV/ARB message sources into type-safe Dart via CLI or `build_runner` with zero runtime parsing. Use `flutter_localizations` + `intl` (`gen-l10n`/ARB) instead when no third-party generator is wanted (note ARB cannot express lists or maps).

## Setup

```yaml
# pubspec.yaml (slang_build_runner 4.19 caps build <5.0.0; build_runner ^2.17 fails solving)
dependencies:
  slang: ^4.18.0
  slang_flutter: ^4.18.0        # context.t, TranslationProvider (@:.sibling links need 4.19.0)
dev_dependencies:
  build_runner: ^2.15.1
  slang_build_runner: ^4.18.0
```

When both `slang.yaml` (CLI) and `build.yaml` (`build_runner`) exist, `slang.yaml` takes precedence in CLI lookup—keep them in sync or use only one:

```yaml
# slang.yaml (mirror under targets.$default.builders.slang_build_runner.options in build.yaml)
base_locale: en
fallback_strategy: base_locale  # none | base_locale | base_locale_empty_string (default: none)
input_directory: lib/i18n
input_file_pattern: .i18n.json  # .json | .yaml | .csv | .arb
output_directory: lib/i18n
output_file_name: translations.g.dart
lazy: false                     # default: true
timestamp: false                # omit "Built on" header so CLI and build_runner outputs match
```

In `build.yaml`, also set `locale_handling: true` and `flutter_integration: true` (both default `true`).

## Message Sources & Modifiers

One file per locale under `lib/i18n/` (`en.i18n.json`, `ar.i18n.json`, `zh-Hans.i18n.json`):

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

- **Parameters**: `$name` by default (`braces` or `double_braces` via `string_interpolation`).
- **Plurals**: CLDR keys (`zero`/`one`/`two`/`few`/`many`/`other`) mark cardinals; `(ordinal)` selects ordinals; `(param=count)` renames the default `n`. A bare `(count)` is NOT a modifier—it generates `({required num n, required Object count})`.
- **Rich text, links, enums**: `(rich)` accepts `TextSpan`/builders; `@:abs.path`, `@:.sibling`, escaped `@:{fields.name}`; `greet(context=GenderContext)` generates an enum (`imports:` + `generate_enum: false` reuses one). Modifiers combine: `apple(plural, rich)`.

## Generated Code & Locale Switching

```dart
String a = t.home.greeting(name: 'Tom');        // global accessor: does NOT rebuild on locale change
// Wrap app in TranslationProvider(child: MyApp()), then in build():
final tr = Translations.of(context);            // or context.t — rebuilds on locale change
String b = tr.home.attemptsRemaining(count: 3);
```

- `AppLocale` enum (`en`, `ar`, `zhHans`) exposes `.flutterLocale`, `.languageTag`, `.translations`.
- `LocaleSettings.setLocale(AppLocale)`, `setLocaleRaw(String)`, `useDeviceLocale()` (listens to OS changes; setters disable that listener by default), `setLocaleSync`, `useDeviceLocaleSync`, `getLocaleStream()`.
- `MaterialApp`: pass `locale: TranslationProvider.of(context).flutterLocale`, `supportedLocales: AppLocaleUtils.supportedLocales`, and `GlobalMaterialLocalizations.delegates` (needs `flutter_localizations` SDK dep).
- Startup: after `WidgetsFlutterBinding.ensureInitialized()`, load persisted `languageTag` -> `await LocaleSettings.setLocale(locale)`, else `useDeviceLocale()`.
- iOS/macOS: list each locale in `Info.plist` `CFBundleLocalizations` or run `dart run slang configure`.

## Regeneration, Analysis & Testing

- **CLI (recommended)**: `dart run slang` overwrites committed `*.g.dart`. Drift check: `dart run slang && git diff --exit-code` (requires `timestamp: false`).
- **build_runner**: `dart run build_runner build` (`-d` / `--delete-conflicting-outputs` are ignored since `build_runner` 2.7.0 because conflicting-output deletion became automatic). On cold cache with committed output, the default builder fails with `Asset already exists`—delete `translations*.g.dart` before regenerating or use the `legacy` builder.
- **Analyze**: `dart run slang analyze` writes `_missing_translations.json` and `_unused_translations.json` (`--full` scans Dart sources; `--exit-if-changed` exits 1 only if existing on-disk reports change). Missing keys only report when `fallback_strategy != none`.
- **Tests**: `build()` returns a `Future`—`await` it or call `buildSync()`. Assert every `AppLocale.languageCode` is in `kMaterialSupportedLanguages`.

## Official `gen-l10n` Alternative

```yaml
# pubspec.yaml: add flutter_localizations (sdk: flutter), intl: any, and flutter: generate: true
# l10n.yaml:
arb-dir: lib/l10n
template-arb-file: app_en.arb
output-localization-file: app_localizations.dart
```

Generates into `arb-dir` (import `l10n/app_localizations.dart`; no `package:flutter_gen`). Wire `AppLocalizations.delegate`, `GlobalMaterialLocalizations.delegates`, `AppLocalizations.supportedLocales`; read via `AppLocalizations.of(context)!.helloWorld`.

## Pitfalls

- **Never hand-edit `*.g.dart`**: edit `*.i18n.json` and regenerate; guard with `git diff --exit-code`.
- **Locale code normalization**: `zh-Hans.i18n.json` becomes `AppLocale.zhHans` (file name != enum identifier).
- **Global `t` in widgets**: silently misses locale switches; use `context.t` / `Translations.of(context)` under `TranslationProvider`.
- **`fallback_strategy: none` (default)**: missing keys in secondary locales fail Dart compilation even though `dart run slang` exits 0.
- **Missing plural resolver**: languages without a built-in resolver (`zh`, etc.) log an error and fall back to defaults rather than throwing; call `LocaleSettings.setPluralResolver`. Built-ins: `ar`, `cs`, `de`, `en`, `es`, `fr`, `he`, `it`, `ja`, `pl`, `ru`, `sv`, `uk`, `vi`.
- **RTL goldens**: Arabic/RTL mirrors layout; pin locale, font (e.g. Noto Sans Arabic), viewport, and text scale in golden tests.
