# rust-simd-crates — extracted sources and provenance

## Provenance & verification notes
- Crate versions, release dates, and download counts from the crates.io API as of 2026-11-05; source-level dispatch claims re-grepped from published tarballs on 2026-11-05.
- Stable compilation checks: 40 surveyed crates built on `aarch64-apple-darwin` (rustc 1.99.1) and 38 passed `cargo check --target x86_64-unknown-linux-gnu` (`blake3` and `zstd` excluded due to C/asm build). Smoke-run on M3 Max: `flate2+zlib-rs`, `simd-json` 0.19.0, `sonic-rs` 0.5.10, `base64` 0.23.1.
- Local measurements marked `[local]`: Apple M3 Max, rustc 1.98.1 on 2026-10-02 (`f16` 1.82×, `bf16` 1.62×, `int8` 3.44× vs `f32` DRAM stream; `prost` 0.14.4 varint decode 496.5M/s / 1.74 GB/s, encode 109.5M/s).
- Vendor/author-reported figures not independently reproduced: `sonic-rs` vs `simd-json` vs `serde_json` (Xeon 8260), `crc32fast` 1.0.0 vs `crc` 1.8.1, `crc-fast`, `simd-adler32` (i5-8300H), `escape-simd`/`json-escape-simd`, `encodify` (M5 Max / Zen 2), `base64-turbo` (EPYC Zen 5), `smoothutf8` (Sapphire Rapids / Graviton4), `frizbee`, `lz4_flex` (Ryzen 7 5900HX, rustc 1.69), `turbovec` (arXiv 2504.19874), `bitpacking`, `amx-rs` (M4 Pro VM), `rustls` perf reports (2024-01-04, 2024-10-18, 2024-10-31, 2026-03-07), `rscrypto` P-256 ECDH snapshot, `image-png` Chromium M139 QOI corpus, `jxl-rs` Chrome/Firefox, Polar Signals S2 Graviton SHA256 case study.
- Discovery check (2026-11-05): `awesome-rust` and `awesome-simd` omit `fearless_simd`, `wide`, `pulp`, `rten-simd`, `argminmax`, `matrixmultiply`; Cargo manifest adoption checked via GitHub code search on 2026-11-05.
- Negative-result crates.io searches & source greps: 2026-11-05 (DNS zone, URL, HTML sanitizer, date, geometry, integer formatting).

## URLs from SKILL.md
- hashbrown group mod: https://github.com/rust-lang/hashbrown/blob/main/src/control/group/mod.rs
- hashbrown raw: https://github.com/rust-lang/hashbrown/blob/main/src/raw.rs
- hashbrown-tldr: https://faultlore.com/blah/hashbrown-tldr/
- gemm: https://github.com/sarah-quinones/gemm
- rten quantization docs: https://github.com/robertknight/rten/blob/main/docs/quantization.md
- half docs: https://docs.rs/half/latest/half/
- candle: https://github.com/huggingface/candle
- burn-flex: https://github.com/tracel-ai/burn/tree/main/crates/burn-flex
- Symphonia BENCHMARKS.md: https://github.com/pdeljanov/Symphonia/blob/main/BENCHMARKS.md
- audio-blocks: https://github.com/neodsp/audio-blocks
- ripgrep discussion #2444 (case-insensitive Teddy): https://github.com/BurntSushi/ripgrep/discussions/2444
- Shnatsel 2026 SIMD survey: https://shnatsel.github.io/state-of-simd-rust-2026/
- prost issue #279 (varint-simd): https://github.com/tokio-rs/prost/issues/279

## URLs from references/crates-numeric-media.md
- Shnatsel 2026 SIMD survey: https://shnatsel.github.io/state-of-simd-rust-2026/
- safe_arch: https://github.com/Lokathor/safe_arch
- simd-adler32: https://github.com/mcountryman/simd-adler32
- matrixmultiply: https://github.com/bluss/matrixmultiply/
- simba: https://github.com/dimforge/simba
- crc-fast-rust: https://github.com/awesomized/crc-fast-rust
- blake2_simd: https://github.com/oconnor663/blake2_simd
- rust-gearhash: https://github.com/srijs/rust-gearhash
- argminmax: https://github.com/jvdd/argminmax
- fast_image_resize: https://github.com/cykooz/fast_image_resize
- vello: https://github.com/linebender/vello
- oxiblas: https://github.com/cool-japan/oxiblas
- reed-solomon-simd: https://github.com/AndersTrier/reed-solomon-simd
- NumKong: https://github.com/ashvardanian/NumKong
- cfavml: https://github.com/ChillFish8/cfavml
- rustls perf: https://rustls.dev/perf/
- rustls 2026-03-07 report: https://rustls.dev/perf/2026-03-07-report/
- rustls 2024-10-31 ARM64 report: https://rustls.dev/perf/2024-10-31-arm64/
- rustls 2024-10-18 report: https://rustls.dev/perf/2024-10-18-report/
- memorysafety.org rustls performance: https://www.memorysafety.org/blog/rustls-performance/
- rscrypto benchmark OVERVIEW: https://github.com/loadingalias/rscrypto/blob/main/benchmark_results/OVERVIEW.md
- sha2 README: https://raw.githubusercontent.com/RustCrypto/hashes/master/sha2/README.md
- image-rs PNG adoption: https://blog.image-rs.org/2026/06/18/png-adoption.html
- image CHANGES.md: https://github.com/image-rs/image/blob/main/CHANGES.md
- zune-jpeg: https://github.com/etemesi254/zune-image/tree/dev/crates/zune-jpeg
- jxl-rs: https://github.com/libjxl/jxl-rs
- Mozilla standards-positions #1064: https://github.com/mozilla/standards-positions/pull/1064
- Mozilla dev-platform JPEG XL thread: https://groups.google.com/a/mozilla.org/g/dev-platform/c/3YMV4MS34KA
- Firefox JPEG XL blog: https://tonisagrista.com/blog/2026/firefox-jpegxl/
- Polar Signals S2 profiling post: https://www.polarsignals.com/blog/posts/2025/02/11/doubling-throughput-with-continuous-profiling-and-optimization

## URLs from references/crates-text-parsing.md
- smooth-utf8: https://github.com/iainmcgin/smooth-utf8
- simd_cesu8: https://github.com/seancroach/simd_cesu8
- frizbee: https://github.com/saghen/frizbee
- sonic-rs: https://github.com/cloudwego/sonic-rs
- simdutf-rs: https://github.com/Nugine/simdutf-rs
- sliceslice-rs: https://github.com/cloudflare/sliceslice-rs
- Lemire SIMD itoa blog (2026-05-18): https://lemire.me/blog/2026/05/18/simd-accelerated-integer-to-string-conversion/
- regex internals: https://burntsushi.net/regex-internals/
- regex-automata prefilter docs: https://docs.rs/regex-automata/latest/regex_automata/util/prefilter/
- ripgrep discussion #2444: https://github.com/BurntSushi/ripgrep/discussions/2444
- regex CHANGELOG: https://github.com/rust-lang/regex/blob/master/CHANGELOG.md
- ICU4X string representation: https://github.com/unicode-org/icu4x/blob/main/documents/design/string_representation.md
- ICU4X zerovec README: https://github.com/unicode-org/icu4x/blob/main/utils/zerovec/README.md
- ICU4X code point trie: https://github.com/unicode-org/icu4x/blob/main/documents/design/properties_code_point_trie.md
- unicode-ident: https://github.com/dtolnay/unicode-ident
- unicode-bidi: https://github.com/servo/unicode-bidi
- unicode-normalization: https://github.com/unicode-rs/unicode-normalization
- xxUTF: https://github.com/dzfrias/xxUTF
- simd-normalizer repo: https://github.com/DevExzh/simd-normalizer
- simd-normalizer crate: https://crates.io/crates/simd-normalizer
- xxutf-rs repo: https://github.com/dzfrias/xxutf-rs
- xxutf-rs crate: https://crates.io/crates/xxutf-rs
