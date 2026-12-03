---
name: flutter-slang
description: Localize Flutter apps with slang v4 code generation (JSON messages compiled to type-safe Dart, context.t, AppLocale, locale switching, drift checks) or the official gen-l10n/ARB workflow. Use when adding, wiring, or debugging Flutter translations.
---

# Flutter localization with slang

`slang` v4 compiles JSON/YAML/CSV/ARB message sources into type-safe Dart via CLI or `build_runner` with zero runtime parsing. Use `flutter_localizations` + `intl` (`gen-l10n`/ARB) instead when no third-party generator is wanted (note ARB cannot express lists or maps).

## Setup

```yaml
# pubspec.yaml (CLI generation; retain the app's existing SDK constraint)
dependencies:
  flutter:
    sdk: flutter
  flutter_localizations:
    sdk: flutter
  slang: ^4.19.2
  slang_flutter: ^4.19.0
dev_dependencies:
  flutter_test:
    sdk: flutter
```

Add `build_runner` and `slang_build_runner` to dev dependencies only when using that generator. Solve them against the app's SDK and the builder's `build` constraint and keep the lockfile. When both `slang.yaml` (CLI) and `build.yaml` exist, the CLI prefers `slang.yaml`. Keep options in sync or choose one generator:

```yaml
# slang.yaml (mirror under targets.$default.builders.slang_build_runner.options in build.yaml)
base_locale: en
fallback_strategy: base_locale  # none | base_locale | base_locale_empty_string (default: none)
input_directory: lib/i18n
input_file_pattern: .i18n.json  # .json | .yaml | .csv | .arb
output_directory: lib/i18n
output_file_name: translations.g.dart
lazy: false                     # eager example below; default: true
timestamp: false                # omit "Built on" header so CLI and build_runner outputs match
```

In `build.yaml`, also set `locale_handling: true` and `flutter_integration: true` (both default `true`).

## Message Sources & Modifiers

One file per locale under `lib/i18n/`. For example, `en.i18n.json`:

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

For the app below, also add `ar.i18n.json` with `{"home":{"greeting":"مرحبًا، $name"}}`.

- **Parameters**: `$name` by default (`braces` or `double_braces` via `string_interpolation`).
- **Plurals**: CLDR keys (`zero`/`one`/`two`/`few`/`many`/`other`) mark cardinals; `(ordinal)` selects ordinals; `(param=count)` renames the default `n`. Use the same plural parameter name and type in every locale. Pass a separately formatted label as a different parameter. A bare `(count)` does not rename the plural parameter.
- Test the installed resolver at zero, category boundaries, and decimal counts when supported by the product. In slang 4.19.2, Polish zero selects `zero` when supplied and otherwise `other`. If your contract requires a different category, supply and test a custom resolver. Read `context.t` inside a dialog or bottom sheet's builder so an open route also updates on locale changes.
- A recognized locale tag can still lack a built-in plural resolver (e.g. Slovenian in slang 4.19.2). Register a custom resolver through generated `LocaleSettings.setPluralResolver(locale: ..., cardinalResolver: ...)` and await registration before rendering. With eager translations use `setPluralResolverSync`. Test generated message calls after registration, including representative decimal inputs, so a helper-only test cannot pass while the app still uses the built-in fallback.
- **Rich text, links, enums**: `(rich)` accepts `TextSpan`/builders; `@:abs.path`, `@:.sibling`, escaped `@:{fields.name}`; `greet(context=GenderContext)` generates an enum (`imports:` + `generate_enum: false` reuses one). Modifiers combine: `apple(plural, rich)`.

## Wire the App and Switch Locale

This app uses eager codegen (`lazy: false`), which allows sync startup, locale switches, and resolver registration. The provider sits above `MaterialApp` so both Flutter's own widgets and `context.t` update. Read translations inside the widget or route that displays them.

```dart
// lib/main.dart
import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'i18n/translations.g.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  LocaleSettings.useDeviceLocaleSync();
  runApp(localizedApp());
}

Widget localizedApp() => TranslationProvider(child: const _App());

class _App extends StatelessWidget {
  const _App();

  @override
  Widget build(BuildContext context) => MaterialApp(
    locale: TranslationProvider.of(context).flutterLocale,
    supportedLocales: AppLocaleUtils.supportedLocales,
    localizationsDelegates: GlobalMaterialLocalizations.delegates,
    home: Scaffold(body: Builder(builder: (context) {
      return TextButton(
        key: const Key('open-language'),
        onPressed: () => showModalBottomSheet<void>(
          context: context,
          builder: (sheetContext) => TextButton(
            key: const Key('choose-arabic'),
            onPressed: () => LocaleSettings.setLocaleSync(AppLocale.ar),
            child: Text(
              sheetContext.t.home.greeting(name: 'Sam'),
              key: const Key('sheet-greeting'),
            ),
          ),
        ),
        child: const Text('Open language picker'),
      );
    })),
  );
}
```

- **Lazy (`lazy: true`)**: make startup async and await `LocaleSettings.useDeviceLocale()` before `runApp`; await `setLocale(AppLocale)` from the picker. Await custom `setPluralResolver` registration before rendering. If a saved language tag exists, await `setLocaleRaw(tag)` instead of following the OS; the eager equivalent is `setLocaleRawSync(tag)`. Locale setters disable OS tracking by default.
- `AppLocale` values expose `.flutterLocale`, `.languageTag`, and `.translations`. `Translations.of(context)` and `context.t` subscribe to changes; global `t` is for code that needs a one-time lookup. `LocaleSettings.getLocaleStream()` exposes changes outside widgets.
- iOS/macOS: list each locale in `Info.plist` `CFBundleLocalizations` or run `dart run slang configure`.

## Regeneration, Analysis & Testing

- **CLI (recommended)**: `dart run slang` overwrites committed `*.g.dart`. With `timestamp: false`, regenerate on a clean checkout and require an empty `git status --porcelain --untracked-files=all -- lib/i18n` (use your output path). This catches newly generated files as well as changes to tracked files.
- **build_runner**: `dart run build_runner build` (`-d` / `--delete-conflicting-outputs` are ignored since `build_runner` 2.7.0). If the default builder reports `Asset already exists` for committed output on a cold cache, remove only the known generated files before regenerating or switch to the [legacy builder](https://github.com/slang-i18n/slang#i-get-an-asset-already-exists-error-when-building). Disable `slang_build_runner` and enable `slang_build_runner:legacy` in `build.yaml`, moving your options to the enabled builder. Apply the same generated-output drift check whichever generator runs in CI.
- **Analyze**: `dart run slang analyze` writes `_missing_translations.json` and `_unused_translations.json` (`--full` scans Dart sources; `--exit-if-changed` exits 1 only if existing on-disk reports change). Missing keys only report when `fallback_strategy != none`.
- **Tests**: `build()` returns a `Future`—`await` it or call `buildSync()`. Assert every `AppLocale.languageCode` is in `kMaterialSupportedLanguages`.

### Validate the Generated Contract

1. In a clean checkout run `flutter pub get`, the chosen generator, and `flutter analyze`. With committed generated files, fail CI on tracked changes **or** new locale files:

   ```sh
   dart run slang &&
     test -z "$(git status --porcelain --untracked-files=all -- lib/i18n)"
   ```

2. Assert category selection through the generated translation call, such as `AppLocale.ar.translations.home.attemptsRemaining(count: input)`. With lazy loading, await `LocaleSettings.setLocale(AppLocale.ar)` before reading managed translations. `AppLocale.ar.build()` creates an independent instance; use the managed `.translations` to verify `LocaleSettings` overrides. Assert actual translated values or use distinct fixture messages for each branch. Cover one count per relevant category, counts on both sides of boundaries (including repeated modulo cycles when applicable), and fractions when supported. Arabic 0/1/2/5/11/102 exercises all six categories in 4.19.2. Test the locked default before registering a custom resolver and verify the generated output again after registration.
3. Widget-test the real app wrapper and keep the modal mounted during the switch. Use a keyed element inside the modal so a title elsewhere cannot satisfy the check. Import `main.dart`, the generated translations, Material and `flutter_test` in this test:

   ```dart
   testWidgets('open language picker updates', (tester) async {
     final previous = LocaleSettings.currentLocale;
     addTearDown(() => LocaleSettings.setLocaleSync(previous));
     LocaleSettings.setLocaleSync(AppLocale.en);
     await tester.pumpWidget(localizedApp());
     await tester.tap(find.byKey(const Key('open-language')));
     await tester.pumpAndSettle();

     final greeting = find.byKey(const Key('sheet-greeting'));
     expect(tester.widget<Text>(greeting).data, 'Welcome, Sam');
     await tester.tap(find.byKey(const Key('choose-arabic')));
     await tester.pumpAndSettle();
     expect(tester.widget<Text>(greeting).data, 'مرحبًا، Sam');
     expect(Localizations.localeOf(tester.element(greeting)).languageCode, 'ar');
   });
   ```

   Keep generated-contract tests separate from widget tests. Check Flutter's delegates for each supported locale and restore shared locale state after tests. A resolver override persists in the test isolate; use separate tests with isolated state for default and overridden behavior.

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

- **Generated files:** change the message source or generator configuration and rerun generation. Use the drift check above for committed output.
- **Locale code normalization**: `zh-Hans.i18n.json` becomes `AppLocale.zhHans` (file name != enum identifier).
- **Global `t` in widgets**: silently misses locale switches; use `context.t` / `Translations.of(context)` under `TranslationProvider`.
- **`fallback_strategy: none` (default)**: missing keys in secondary locales fail Dart compilation even though `dart run slang` exits 0.
- **Missing plural resolver**: languages without a built-in resolver (`zh`, etc.) log an error and fall back to defaults rather than throwing; call `LocaleSettings.setPluralResolver`. Built-ins: `ar`, `cs`, `de`, `en`, `es`, `fr`, `he`, `it`, `ja`, `pl`, `ru`, `sv`, `uk`, `vi`.
- **RTL goldens**: Arabic/RTL mirrors layout; pin locale, font (e.g. Noto Sans Arabic), viewport, and text scale in golden tests.
