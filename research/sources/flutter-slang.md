# flutter-slang — Sources & Verification

## Verification notes
- Re-verified 2026-11-05 on Flutter 3.47.8 / Dart 3.13.7 with `slang` 4.19.2 (published 2026-09-12), `slang_flutter` 4.19.0, `slang_build_runner` 4.19.0, `build_runner` `^2.15.1` (resolves to 2.16.2; `^2.17.0` fails version solving because `slang_build_runner` 4.19.0 caps `build <5.0.0`).
- Starter convention under `/Users/hmziq/os/flutter-starter`: `docs/architecture.md`, `pubspec.yaml`, `slang.yaml`, `build.yaml`, `lib/i18n/`, `lib/bootstrap.dart`, settings, `justfile`, `test/goldens/`.
- Note: `slang.dev` (checked 2026-11-05) does not serve package docs (root is an unrelated site; `/docs` is 404); pub.dev READMEs are canonical.

## URLs
- slang README/API docs v4.19.2: https://pub.dev/packages/slang
- slang source (Codeberg): https://codeberg.org/Tienisto/slang
- slang_flutter v4.19.0: https://pub.dev/packages/slang_flutter
- slang_build_runner v4.19.0: https://pub.dev/packages/slang_build_runner
- `Asset already exists` issue (slang #351, open 2026-11-05): https://github.com/slang-i18n/slang/issues/351
- `Asset already exists` issue (dart-lang/build #4402, open 2026-11-05): https://github.com/dart-lang/build/issues/4402
- build_runner changelog: https://pub.dev/packages/build_runner/changelog
- Flutter internationalization guide (`flutter_localizations`, `intl`, `l10n.yaml`, ARB, `flutter gen-l10n`): https://docs.flutter.dev/ui/internationalization
