---
name: rust-i18n
description: "Localize Rust apps with the Longbridge rust-i18n crate, including GPUI / gpui-component apps: init, locale files, runtime switching, component-string overrides, and cargo i18n extraction. Not for date, number, or plural formatting."
---

# rust-i18n

Compile-time message localization via YAML/JSON/TOML locale files, a global `t!` macro, fallback chains, and `gpui-component` string overrides. Scope is message selection only—`set_locale` does not format dates, numbers, currencies, units, or plurals.

## Install and Initialization

Depend on `rust-i18n = "4"` (`"4.2"` minimum for `extend!` component overrides; do not confuse with the unrelated `rust_intl` crate). Initialize **once** per crate that calls `t!` (`t!` expands to `crate::_rust_i18n_t!`):

```rust
#[macro_use]
extern crate rust_i18n;

i18n!("locales", fallback = "en");             // single fallback
// i18n!("locales", fallback = ["en", "es"]);  // priority chain
// i18n!("locales", minify_key = true);        // hash literals > minify_key_thresh (127)
// i18n!("locales", backend = RemoteI18n::new());
```

- `minify_key = true` options: `minify_key_len` (default 24), `minify_key_prefix` (default `""`), `minify_key_thresh` (default 127). `tkv!("...")` returns `(key, message)`.
- `Cargo.toml` `[package.metadata.i18n]`: `available-locales = ["en"]`, `default-locale = "en"`, `load-path = "locales"` (used by `cargo i18n` and read by `i18n!` when omitted; keep `load-path` identical to `i18n!`). Note `default-locale` does not set the runtime locale (starts as `"en"` until `set_locale`), and `available_locales!()` reports loaded files, not metadata.
- Feature flags: `load-path` exposes runtime `try_load_locales(path, ignore_if, report_lookup_errors)` (returns parsed map, does not feed `t!`); `log-miss-tr` logs missing keys at warn level (requires `log` in your dependencies).

## Locale Files

Place under `locales/` (relative to `CARGO_MANIFEST_DIR`). YAML is default; `.json` and `.toml` work too. Multiple files merge.

```yaml
# _version: 1 (default) — split per locale (locales/en.yml)
_version: 1
hello: "Hello world"
messages.hello: "Hello, %{name}"
```

```yaml
# _version: 2 — one file per module, mapping locale -> text
_version: 2
hello:
  en: Hello world
  zh-CN: 你好世界
```

Placeholders use `%{name}`; dotted keys form nested paths.

## Runtime API

```rust
use rust_i18n::t;

t!("hello");
t!("hello", locale = "zh-CN");
t!("messages.hello", name = "world");
t!("messages.hello", "name" => "world");
t!("Hello, %{name}, serial: %{sn}", name = "Jason", sn = 123 : {:08}); // std::fmt
```

- `rust_i18n::set_locale("zh-CN")` sets the process-global locale; `rust_i18n::locale()` returns `impl Deref<Target = str>` (write `&*rust_i18n::locale()`).
- `rust_i18n::available_locales!()` lists loaded locales.
- Lookup order: exact locale -> territory fallback (`zh-CN` -> `zh`) -> `fallback` chain -> key string itself.

## Component Overrides (gpui-component / GPUI Kit)

Requires `rust-i18n` >= `4.2` (verify the GPUI / `gpui-component` compatibility floor against your installed crate versions). Define overrides in `_version: 2` under the `gpui_component` namespace:

```yaml
# locales/ui.yml
_version: 2
app:
  save: { en: Save, fr: Enregistrer }
gpui_component:
  Calendar:
    month.January: { fr: Janvier }
```

Register once before `gpui_kit::init(cx)` (a second `extend!` call panics):

```rust
rust_i18n::i18n!("locales", fallback = "en");
// inside app.run(|cx| { ... }):
use gpui_kit::component as gpui_component;
rust_i18n::extend!(gpui_component);
gpui_kit::init(cx);
```

- Merge priority: app value first, then built-in value (partial locales like `fr` are valid).
- `gpui_component` keys only apply to component internals; `t!("gpui_component.Calendar.month.February")` in app code returns the key unless you define it.
- Re-exported accessors: `use gpui_kit::component::{locale, set_locale};`.
- Look up strings at render time and call `cx.notify()` / `cx.refresh_windows()` after `set_locale`—global locale changes do not trigger GPUI repaints.

## Extraction Tooling (`cargo i18n`)

`cargo install rust-i18n-cli` -> `cargo i18n` (experimental): scans Rust sources for untranslated `t!` literals, writes YAML `_version: 2` entries to `locales/TODO.yml`, and exits 1 when new text is found in tested versions (usable as CI gate). `i18n!` compiles `TODO.yml`, so delete or translate it before shipping. Use `-t "key => val"` for dynamic keys. Note: CLI 4.2.4 has no `--locale` flag (exits 2); exit-code and flag behavior are version-dependent, so verify against your installed `cargo i18n` version.

## Pitfalls

- **Locale edits don't rebuild**: Cargo doesn't watch `locales/`. Add `build.rs` with `println!("cargo:rerun-if-changed=locales");`. If using a `rustc-wrapper` cache (e.g. `kache`), rebuild with `RUSTC_WRAPPER=""`.
- **Silent wrong `i18n!` path**: compiles with empty `available_locales!()` and every `t!` returns its key. Touch a `.rs` file and run `RUST_I18N_DEBUG=1 cargo build` to print loaded paths.
- **Silent override no-ops**: `extend!` called after `gpui_kit::init`, wrong namespace (must be `gpui_component`), or misspelled key/locale.
- **Test leakage**: `set_locale` is process-global; restore the prior locale or isolate tests that mutate it.
- **Territory fallback masking**: `zh-CN` silently falls back to `zh` if `zh-CN` is missing.
- **RTL**: `set_locale` selects strings only; it does not mirror UI layout.
