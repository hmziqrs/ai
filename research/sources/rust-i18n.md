# rust-i18n — Sources & Verification

## Verification notes
- Checked 2026-11-05: `rust-i18n` 4.2.4 (published 2026-09-29, MIT), `rust-i18n-cli` 4.2.4, `gpui-component` 0.9.0 (published 2026-11-02).
- Local verification 2026-11-05 on `rustc` 1.99.1 (editions 2021 and 2024) with `rust-i18n` 4.2.4, `rust-i18n-cli` 4.2.4, and `gpui-kit` 0.9.0: samples compiled and run including `extend!` layering against `gpui-component`. Live repaint (`cx.notify()`, `cx.refresh_windows()`) type-checked only.
- Unrelated crate warning: `rust_intl` v0.2.2 (~375 Rust lines, `github.com/voctal/rust-intl`) is a different project.
- README staleness against 4.2.4: `--locale`, `TODO.<locale>.yml`, and `{:08}` output examples in README are stale.

## URLs
- `rust-i18n` README / repo: https://github.com/longbridge/rust-i18n
- `rust-i18n` v4.2.4 source: https://github.com/longbridge/rust-i18n/tree/v4.2.4
- docs.rs `rust_i18n` 4.2.4: https://docs.rs/rust-i18n
- crates.io `rust-i18n`: https://crates.io/crates/rust-i18n
- crates.io `rust_intl` (unrelated): https://crates.io/crates/rust_intl
- crates.io `gpui-component`: https://crates.io/crates/gpui-component
- GPUI Kit i18n docs: https://gpui-kit.com/docs/i18n
- gpui-component repo (redirects to gpui-kit): https://github.com/longbridge/gpui-component
