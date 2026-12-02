# rust-string-perf — Sources & Verification

## Verification notes
- Local measurements on Apple M3 Max, `rustc` 1.99.1, 2026-11-05 (`size_of`, allocation counts, case-conversion timings): `compact_str` 0.10.0, `smol_str` 0.3.7, `ecow` 0.3.1, `arcstr` 1.2.0, `ustr` 1.1.0, `lasso` 0.7.3, `smartstring` 2.0.0.
- 3p numbers: `rosetta-rs/string-rosetta-rs` 2026-03-09 run (`compact_str` 0.9.0, `ecow` 0.2.6, `arcstr` 1.2.0, `smartstring` 1.0.1); `SmolStr` removed from suite in favor of `ecow`. `smartstring` 2.0.0 (2026-11-01) and `compact_str` 0.10.0 postdate that run.
- `lasso` benches: 2020-era (`rustc` 1.44.1, Ryzen 9 3900X, Windows 10), author-reported.
- `fasterthanli.me` serde_json 1,000-record ledger: 2020.

## URLs
- rosetta-rs string benchmarks: https://github.com/rosetta-rs/string-rosetta-rs
- fasterthanli.me, "Small strings in Rust": https://fasterthanli.me/articles/small-strings-in-rust
- Steve Klabnik, "When should I use String vs &str?": https://steveklabnik.com/writing/when-should-i-use-string-vs-str/
- Cloudflare, "How we saved 100 terabytes of memory by optimizing 1.1.1.1's DNS cache": https://blog.cloudflare.com/dns-cache-memory-optimization-1111/
- casefold benchmarks: https://github.com/github/rust-gems/tree/main/crates/casefold
- `compact_str`: https://github.com/ParkMyCar/compact_str
- `ecow`: https://github.com/typst/ecow
- `smol_str`: https://github.com/rust-lang/rust-analyzer/tree/master/lib/smol_str
- `arcstr`: https://github.com/thomcc/arcstr
- `lasso`: https://github.com/Kixiron/lasso
- `ustr`: https://github.com/anderslanglands/ustr
- `smartstring`: https://codeberg.org/bodil/smartstring
