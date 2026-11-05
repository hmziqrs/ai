# SIMD crates — parsing, serialization, text

All crate data from the crates.io API, 2026-11-05; "source-verified" dispatch claims were
re-grepped that day from the published crate tarballs unless a repository is named.
**No local benchmarks — every perf number is vendor-reported.**

The golden dispatch rule from SKILL.md applies throughout: runtime-dispatched,
stable-Rust crates are the default; sonic-rs's README requires `-C target-cpu=native`;
native builds of anything are non-distributable.

## Full table — parsing, serialization, text

| Crate | Accelerates | Dispatch | Latest (date) | DLs total/recent | Key gotchas |
|---|---|---|---|---|---|
| **simd-json** | JSON parse (DOM + serde) | Runtime (default feature `runtime-detection`, x86 only): AVX2 when `avx2`+`pclmulqdq` are detected, else SSE4.2, else native Rust; NEON; wasm simd128 at compile time (`algorithm()` returned NEON on an M3 Max, stable 1.99.1) | 0.19.0 (2026-10-27); **MSRV 1.88** | 24.3M / 6.29M | Not a type-level drop-in: **every parse entry point takes `&mut`** (in-place unescaping); ships `BorrowedValue`/`OwnedValue`/`Tape`, not `serde_json::Value`; f64 numbers not `Eq` without `ordered-float` feature; allocator-sensitive (recommends snmalloc/mimalloc/jemalloc); hot-loop reuse via `to_tape_with_buffers`/`serde::from_slice_with_buffers`; perf features (known-key/ahash, big-int-as-float, approx-number-parsing); `Deserializer::algorithm()` is a public introspection point for which kernel ran |
| **sonic-rs** | JSON parse+serialize | **Compile-time only** — `src/util/arch/mod.rs` is one cfg_if: x86_64 kernels require `pclmulqdq`+`avx2`+`sse2` **all compiled in** (`x86-64-v3` lacks `pclmulqdq`), else a fallback module; aarch64 NEON (baseline, no flag); sonic-simd's 256-bit level needs compile-time avx2 (else emulated over SSE2/NEON), 512-bit needs the opt-in `avx512` feature. No `is_x86_feature_detected` anywhere; README asks for `-C target-cpu=native` | 0.5.10 (2026-09-11) | 8.52M / 3.67M | Near drop-in for serde_json (serde derive, `json!`, migration doc); on x86_64 without the flags you **silently get the slow path** (verified from the cfg chain); native-built binaries unusable elsewhere; unsafe `*_unchecked` APIs skip UTF-8 validation; non-x86_64/aarch64 = "maybe very slower" (README). Vendor bench (Xeon 8260): twitter struct 827.74 µs vs simd_json 1.0872 ms vs serde_json 2.2895 ms (~2.8×); also beats simd-json on untyped parse. **`lazyvalue` API** (`to_lazyvalue`/`get_from_str`/`get_many`) — pointer-style partial access without building a DOM, its most distinctive perf feature |
| **memchr** | byte find/memmem | SSE2 always on x86_64; AVX2 runtime via `std::is_x86_feature_detected!` only under the crate `std` feature (`src/arch/x86_64/avx2/memchr.rs:93-108` — `cfg(target_feature="avx2")` short-circuits to true); NEON + wasm without std; SWAR fallback | 2.8.3 (2026-07-08) | 1.68B / 441M | memmem drops to Rabin-Karp on very small haystacks, so SIMD gains shrink there; no_std loses runtime AVX2 detection; MSRV 1.61. Rare-byte pair search is public at `memchr::arch::*::packedpair`; regex-automata's substring prefilter reaches it through `memchr::memmem::Finder` |
| **aho-corasick** | multi-pattern search (Teddy) | **Three-layer gating (source-verified in 1.1.5)**: compile-time arch cfg (x86_64 under baseline sse2 — always; aarch64 under neon+little-endian; all else `{None}`), then runtime SSSE3/AVX2 via `is_available_ssse3()/is_available_avx2()` — which under `no_std` return **false**, silently disabling Teddy unless the whole build enables the features; FatAVX2/SlimAVX2/SlimSSSE3/SlimNeon kernel variants | 1.1.5 (2026-08-03) | 1.34B / 321M | Builder skips Teddy at >64 patterns (docs round to "on the order of 100 or so"); construction can fail (auto-fallback to NFA/DFA); docs: faster than Aho-Corasick "sometimes by an order of magnitude"; prefilter ladder starts with memchr on ≤3 rare bytes |
| **regex** | regex matching | **No SIMD of its own** — `perf-literal` (default) pulls memchr + aho-corasick; no core::arch/std::arch in regex or regex-automata sources | 1.13.1 (2026-07-15) | 1.35B / 310M | Prefilter only helps patterns containing literals; put a literal (prefix or rare byte like `@` in `\w+@\w+`) in the pattern; high-FP prefilters can even slow via "ping-ponging between the prefilter search and the regex engine" (regex-automata prefilter docs) |
| **bstr** | byte-string ops | via memchr (only required dep, Cargo.toml:122) | 1.13.1 (2026-08-10) | 492M / 120M | Not a SIMD engine; UTF-8-optional string API |
| **simdutf8** | UTF-8 validation | SSE4.2 + AVX2 runtime on x86 (std); NEON automatic since Rust 1.61; wasm compile-time | 0.1.5 (2024-09-22) | 286M / 106M | `basic::from_utf8` is the drop-in (zero-sized error); `compat` gives std-compatible errors; avoid `opt-level="z"` (kills inlining); `public_imp` feature exposes the raw SIMD implementations and streaming-validation traits; no release in ~2 years |
| **crc32fast** | CRC-32 IEEE | PCLMULQDQ + VPCLMULQDQ (256/512-bit, 8/16 streams; compiled only on Rust 1.89+, MSRV otherwise unchanged); aarch64 crc32 3-way interleaved; runtime in `Hasher::new` (needs std) | 1.5.4 (2026-11-01) | 833M / 223M | README bench 7314 MB/s vs 207 for `crc` — an old table (crc32fast 1.0.0 vs crc 1.8.1), so re-measure against current `crc` |
| **crc32c** | CRC-32C | SSE4.2 CRC32, runtime cpuid unless compiled with +sse4.2; **aarch64 CRC32C documented and auto-enabled on rustc ≥1.80** (README.md:13-14; build.rs:195-197), runtime via `is_aarch64_feature_detected!("crc")` | 0.6.9 (2026-11-02) | 96.9M / 22.3M | Slow release cadence (0.6.8 was 2024-06) |
| **flate2 + zlib-rs** | DEFLATE/zlib/gzip | **Runtime, only with zlib-rs's `std` feature** (source-verified in zlib-rs 0.6.8): `src/cpu_features.rs` uses `is_x86_feature_detected!` for sse/sse4.2/avx2+bmi1+bmi2 (cached in an `AtomicU32`)/avx512f/pclmulqdq and `is_aarch64_feature_detected!` for neon/crc. LoongArch LSX detection also needs the `lsx` feature; wasm32 simd128 is compile-time (`cfg!`). AVX-512 and VPCLMULQDQ kernels are behind zlib-rs's off-by-default `avx512`/`vpclmulqdq` features, which flate2 does not forward. The README's `-Ctarget-cpu=native` advice is optional extra codegen, and native builds remain non-distributable | zlib-rs 0.6.8 (2026-09-15); flate2 1.1.10 (2026-08-28) | zlib-rs 224M / 118M; flate2 818M / 214M | Feature-flag swap: `flate2 = { version = "1", default-features = false, features = ["zlib-rs", "runtime_detection"] }`. **Omit `runtime_detection` (as flate2's README example does) and zlib-rs builds without `std`, turning x86 detection off** — confirm with `cargo tree -e features -i zlib-rs`. flate2's default backend is `rust_backend` (miniz_oxide), NOT zlib-rs; 1.1.10 defaults are `rust_backend` + `runtime_detection`. `-Cllvm-args=-enable-dfa-jump-thread` ≈ +10% only for 16-byte chunks ("a couple percent" under 1 KiB, "not significant" beyond); Trifecta Tech Foundation maintained; repository README: "generally on-par with zlib-ng" |
| **highway** | keyed strong hashing | SSE4.1/AVX2 runtime via `std`; **NEON on aarch64 (NeonHash)**; wasm opt-in; no_std → portable | 1.3.0 (2025-01-11) | 4.19M / 918K | Non-cryptographic; poor for <100-byte payloads |
| **fast-float2** | float parsing | n/a (algorithmic — Eisel-Lemire in scalar code; no core::arch anywhere in src) | 0.2.4 (2026-08-14) | 29.1M / 13.4M | **README recommends std `FromStr`** unless you need parsing from bytes or partial parsers — Rust std adopted the algorithm; maintenance mode. Describe it as "Lemire fast float parsing", not SIMD |
| **jiter** | iterable JSON | **Baseline compile-time SIMD**: `src/simd/` ships x86_64 SSE2 (`#[target_feature(enable="sse2")]`) and aarch64 NEON for string/number chunk decoding — no runtime dispatch, no AVX2 (a source TODO only floats it), not advertised in the README | 0.18.0 (2026-10-23); MSRV 1.88 | 25.4M / 5.16M | Fast, but SIMD-width-capped at baseline; do NOT categorize as SIMD-free — and it still isn't the pick when you want AVX2 kernels (that's simd-json/sonic-rs) |
| **rapidhash** | non-SIMD hashing (listed so the skill does NOT recommend it as SIMD) | — | 4.5.1 (2026-07-03) | 57.2M / 32.9M | explicitly "no dependency on vectorized or cryptographic hardware instructions" (README:9) |
| **smoothutf8** | UTF-8 validation, short strings | Portable SWAR/DFA path by default. `-C target-cpu=x86-64-v3` adds an AVX2 ASCII prefix scan chosen at compile time (no runtime dispatch, outside the proofs). Runtime dispatch only through the optional `simdutf8` feature, for inputs ≥128 B on x86-64 and ≥64 B on aarch64. Features are `alloc`, `simdutf8`, `verus`; there is no `std` feature | 0.2.3 (2026-06-29); MSRV 1.60 | 2.12M / 2.00M | Portable build machine-checked against Unicode §3.9 Table 3-7 (the README states what the proof does not cover); no_std, zero-dep by default. Vendor criterion medians (Sapphire Rapids, Graviton4): **2–5× faster than `core::str::from_utf8` and `simdutf8` on ≤32-byte ASCII**. simdutf8 already wins at 128 B on Sapphire Rapids (5.26 vs 6.58 ns) and the default build is only 1.0–1.6× core at 64 KiB, so long inputs want `x86-64-v3` or the `simdutf8` feature. `SlackBuf`/`verify_with_slack` zero-copy API. https://github.com/iainmcgin/smooth-utf8 |
| **simd_cesu8** | CESU-8 / Modified UTF-8 | **SIMD path is nightly-only**: the crate's `nightly` feature turns on `core::simd`; stable builds use word-at-a-time code, with simdutf8 for validation | 1.2.0 (2026-07-13); MSRV 1.85 | 66.3M / 46.8M | The JNI string path: `jni` 0.22.4 and `simdnbt` require it, `android-activity` and `yara-x` have it optional. README "extremely" recommends the nightly feature and says stable "will be slower", and its benchmarks ran on nightly, so don't quote them for stable builds. https://github.com/seancroach/simd_cesu8 |
| **frizbee** | fuzzy string search (FZF-class) | SIMD Smith-Waterman with affine gaps, multithreaded; own CPUID-based runtime detection on x86 (`src/cpuid.rs`) | 0.13.0 (2026-08-13); MSRV 1.89 | 3.03M / 274K (`neo_frizbee` 0.13.3, same repository: 375K / 190K) | README, typo resistance disabled: ~4× nucleo, ~5× fzf; **20× on unicode** (vendor). Multi-pattern query syntax. Used by blink.cmp, atuin, television, skim. https://github.com/saghen/frizbee |
| **sonic-number** | SIMD float-number parsing (standalone) | **Compile-time** (`src/arch/mod.rs`): x86_64 kernel needs `avx2`+`sse2` compiled in, aarch64 NEON, else a fallback module | 0.1.3 (2026-09-11) | 7.18M / 3.44M | sonic-rs's number kernel published on its own, for float parsing without the JSON machinery. https://github.com/cloudwego/sonic-rs |
| **simdutf** | UTF validation + transcoding (C++ bindings) | C++ side | 0.7.0 (2026-02-08); MSRV 1.78 | 213K / 143K | Rust binding of the C++ **simdutf** library; pick it when transcoding, not just validating, is the job. https://github.com/Nugine/simdutf-rs |
| **sliceslice** | single-pattern substring search | **No detection in the crate**: `DynamicAvx2Searcher::new` and `search_in` are `unsafe` and assume AVX2, so the caller must check first. aarch64 and wasm32 modules; `stdsimd` feature is nightly | 0.4.3 (2024-06-29) | 7.76M / 1.54M | Cloudflare's, 105★. No release since 2024-06-29 (repository pushed 2026-04-23). `memchr::memmem` gives runtime dispatch without `unsafe`. https://github.com/cloudflare/sliceslice-rs |

Tier-2 2026 text wave (row-worthy when the niche fits; descriptions are the crates' own, not
vetted here): `utf16-simd` 0.2.0 (UTF-16→UTF-8 escaping for JSON/XML), `xutf` 2.2.0
(permissive UTF-8/16/32 transcoding + BOM detection), `simd-utf16-len` 0.4.0 (UTF-16 length
from UTF-8 strings), `memspan` 0.1.3 (byte-class scanning for lexers;
AVX-512/AVX2/SSE4.1/NEON/WASM), `simdsieve` 0.1.5 (byte-pattern pre-filtering), `zlob` 1.8.0
(SIMD glob matching), `fff-search` 0.11.0 ("Faboulous & Fast File Finder").

**No SIMD integer *formatting* crate found in Rust** (crates.io searches on 2026-11-05 for
"itoa simd" and "integer formatting simd"; `simditoa` is not on crates.io; none found, not
proof of absence). The technique to port when someone asks for fast itoa: Lemire and
Champagne Gareau, 2026 — AVX-512 IFMA `_mm512_madd52lo/hi_epu64` with per-lane reciprocal
powers of ten (**two instructions produce eight digits**), masked stores for variable
length, 1.4–2× over the best competitors per the authors
(https://lemire.me/blog/2026/05/18/simd-accelerated-integer-to-string-conversion/; reference
code: github.com/simditoa/simditoa, github.com/fastfloat/int_serialization_benchmark).

Related non-crypto row: **ahash** 0.8.12 (885M DL) is the hashmap pick, but its AES path
is **compile-time only** (`cfg(target_feature = "aes")` in `src/lib.rs`). `runtime-rng`
only seeds keys. A default x86_64 build uses the fallback hasher.

## The incumbent codec family — frozen but ubiquitous

All in the Nugine/simd monorepo, MIT, "relies heavily on unsafe code", algorithms
credited to 0x80.pl/aqrit. Repo last pushed 2026-08-30, but **no crate release since
2022-12-28** — 2022 vintage, fine for SSE2/AVX2/NEON, check before betting on newer ISAs:

- **base64-simd** 0.8.0 — 184M total / 55.6M recent
- **uuid-simd** 0.8.0 — 60.7M / 29.7M; unmatched for UUID parse/format
- **hex-simd** 0.8.0 — 3.05M / 1.18M
- **simd-abstraction** 0.7.1 — the framework beneath them, 20.0M
- `unicode-simd`/`base32-simd` 0.0.1 are **yanked placeholders** (no released Nugine
  unicode/base32 crate).

**The mainstream `base64` crate now has SIMD too**: 0.23.1 (2026-08-04; 1.89B / 480M; MSRV
1.71). The default-on `simd-unsafe` feature adds `base64::engine::simd::Simd` (runtime
AVX2/NEON with scalar fallback, needs `std`) plus `Avx2` and `Neon` engines for `no_std`,
for the standard and URL-safe alphabets only. You must select the engine:
`Simd::standard(base64::engine::general_purpose::PAD)` (round-trip compiled and ran on
1.99.1). Existing `general_purpose` code stays scalar. Vendor benches disagree on rank
against base64-simd depending on machine and direction, so measure.

## The Sept-2026 codec wave (freshest part of the niche)

- **faster-hex 1.0.0** (nervosnetwork, 2026-09-23; 67.8M DL; **MSRV 1.95**) — SIMD +
  portable fallback, no_std, fuzzed (libFuzzer x86/ARM, AFL), a bench-compare harness
  against hex/const-hex/hex-simd/fashex/better-hex. **The most credible hex codec today;
  recommend over hex-simd** if the MSRV fits.
- **json-escape-simd 3.1.3** (napi-rs; 4.00M / 2.09M; on crates.io since 2025-09), with
  **escape-simd 0.1.1** (shared kernels, 416K, MIT AND Apache-2.0) and
  **html-escape-simd 0.1.1** (254 downloads) added 2026-09-12. README: "The implementation
  is from sonic-rs; we only take the string escaping part". Repository CI bench, AVX2,
  short strings: 56.23 ns vs serde_json 111.65 vs `v_jsonescape` 151.98. Recommend
  json-escape-simd; html-escape-simd has no adoption yet.
- **encodify 1.0.2** (Stalwart Labs, 2026-10-02; 54K DL) — Base64/Base32/QP/RFC 2047/
  UTF-7/PEM with NEON + runtime-detected SSSE3/AVX2 kernels. Vendor bench, base64 encode,
  64 KiB: Apple M5 Max 25.73 GB/s vs simdutf 25.95, base64-simd 12.83, base64-turbo 12.09;
  EPYC Zen 2 19.2 GB/s, tied with base64-turbo. Adopt for MIME-adjacent formats after it
  settles.
- **base64-turbo 0.6.0** (2026-11-03; 11.6K DL; MSRV 1.93) — README: safe-Rust kernels with
  **Kani + fuzzing**, 81.9/107.8 GiB/s encode/decode at 64 KiB on EPYC 9R45 (Zen 5), ahead
  of encodify at 30.3/33.8 there. Second choice until it matures. The two vendors' results
  disagree across machines, so don't rank them from either README. (better-hex 1.0.1:
  SSSE3/AVX2/AVX-512BW/NEON/WASM128 + constant-time decode, crypto niche, 639 DL.
  hex-turbo/fashex: experimental.)
- Educational/historical, not recommendations: vb64 (companion to mcyoung's
  "Designing a SIMD Algorithm from Scratch", HN 441 pts), bs64, inet-aton (a faithful
  Rust port of Lemire's SSE IPv4 parser, unmaintained since 2023).

## Hidden SIMD inside mainstream text crates (grep-verified)

Use these before adding any dependency — the crate the user already has may already
be accelerated:

- **httparse 1.10.1 (860M DL per crates.io) ships a real SIMD module** —
  `src/simd/{avx2,sse42,neon,swar,runtime,mod}.rs`; SWAR is the default when
  `httparse_simd` is unset; `runtime.rs` dispatches via
  `is_x86_feature_detected!("avx2"/"sse4.2")`; `build.rs` sets `httparse_simd` unless the
  build is `no_std` or Miri, or `CARGO_CFG_HTTPARSE_DISABLE_SIMD=1` is set. Almost nobody
  knows this HTTP parser is SWAR/SIMD-accelerated.
- **quick-xml 0.42.0 (523M)**: memchr accelerates **both the escape path and the
  readers' byte scanning** — src/escape.rs (entity `&`/`;` and CR/UTF-8-lead-byte
  scanning) *and* read paths: `src/reader/slice_reader.rs:273` `memchr2(b'<', b'&')`
  in `read_text` (+ :317 `memchr3`), `src/reader/mod.rs:1202,1228`
  `memchr_iter(b'>')` for Comment/CData scanning, `src/reader/state.rs:114`
  `memchr(b'-')`, `src/parser/element.rs:58` `memchr3_iter(b'>', '\'', '"')`. The
  parsing *logic* is a scalar pull-parser state machine.
- **csv 1.4.0** (284M): memchr on the **writer** path only (quote scanning;
  csv-core/src/writer.rs:4,550); the reader is a DFA/NFA state machine with no SIMD.
  **simd-csv 0.14.0** (Sciences Po médialab, 49.4K / 31.8K DL, 21★) is the niche pick —
  runtime detection, wasm simd128, and an unusually honest README: "Sometimes you will go
  up to ~8 times faster, sometimes you will only go as fast as scalar code". lazycsv 0.3.1
  ("vectorized, lazy-decoding, zero-copy", ~20% over rust-csv) is experimental.
- **bytecount 0.6.9** (171M / 50.0M) — newline/byte counting + UTF-8 code points. **On
  x86/x86_64 its SSE2/AVX2 paths are opt-in** via the `runtime-dispatch-simd` feature, and
  it has no default features. aarch64 and wasm32 paths are unconditional; `generic-simd`
  needs nightly.
- **stringzilla 5.3.2** (C lib with a first-class Rust crate, 107K / 8.05K DL) — SIMD
  search/sorting/hashing/UTF-8 segmentation, claims 10–70× over ICU4C/ICU4X
  (vendor); the strongest general-text recommendation.
- **simdnbt 0.10.0** — the pick for Minecraft NBT specifically (hand-written fast,
  no simd deps).

## Integer vs float parsing (a premise users get wrong)

- **atoi_simd 0.18.1 IS the SIMD integer parser** (SSE4.1/AVX2/NEON, 23.4M DL) —
  needs target-feature flags or falls back to scalar-but-faster.
- **fast-float2 and lexical are NOT SIMD** (algorithmic scalar — say "Lemire fast
  float parsing", not SIMD); **std `FromStr` already adopted the fast-float
  algorithm**, so the std path is the first choice for float parsing.
- **Date parsing**: fastdate, chrono, jiff, and time have no arch code. SIMD RFC 3339
  parsers do exist: **packedtime-rs 0.3.2** (195K DL, 2025-01-06; README: "Parsing uses SSE
  instructions when compiled for a target that supports them") and **rfc3339-fast 0.3.0**
  (222 DL, 2026-08-28; SSSE3/NEON selected at compile time).

## Negative results that correct the premises

These are 2026-11-05 crates.io searches and source greps: "none found", not proof of
absence.

- **simdzone is C, not Rust** (NLnetLabs, language: C per the GitHub API; no
  crates.io entry) — **no SIMD DNS zone parser found in Rust**; simdzone-class
  throughput needs FFI or patience.
- **No pure-Rust SIMD URL parser found** (sorug 0.6.6 is SWAR+memchr, no arch code, 1★, too
  immature; `url` 2.5.8 and `fluent-uri` 0.4.1 have no arch code). **ada-url 4.0.0** (362K
  DL) binds the C++ Ada library, whose bundled source has SSSE3/NEON/SSE2/LSX/RVV paths.
- **No SIMD HTML sanitizer found**: ammonia 4.2.4 (html5ever, no arch code) is the default
  answer; htmlsanitizer 0.2.0 and dom_sanitizer 0.6.0 have no arch code either, and
  bubble-bath's `simd` feature only enables bytecount. **lol_html 3.0.3 has no core::arch in
  its sources** — its speed is mainly streaming design, though it does use `memchr` in a
  few places. SIMD in the HTML space lives in *escaping*: v_htmlescape 0.17.0 (14.5M) and
  the new html-escape-simd. fast-html-parser/fhp-simd 0.1.2 (2026-06-08, runtime
  SSE4.2/AVX2/NEON, 1★) is too early to recommend. simdxml 0.2.1 (XPath 1.0 over flat
  arrays, 2.6× pugixml on DBLP, vendor; 16★) — experimental but genuine.

## Quick rows (text side, condensed)

- **JSON parse+serialize**: `serde_json` (compat baseline) → **simd-json** when one binary
  must run everywhere (runtime dispatch, stable; MSRV 1.88) | **sonic-rs** when the
  serde-shaped API must survive or you control every build (~2.8× over serde_json, vendor
  bench) — but compile-time SIMD: on x86_64 without `avx2`+`pclmulqdq` compiled in, it
  silently runs a fallback path; `lazyvalue` API avoids DOM-building for partial access.
- **Byte search (single/sub-pattern)**: **memchr** (or free via `bstr`; `packedpair`
  for candidate/rare-byte pairs) | `regex` with literal-bearing patterns — SIMD
  arrives automatically inside regex/aho-corasick; put literals in patterns to
  activate prefilters.
- **Multi-pattern search**: **aho-corasick** (Teddy auto-applied) — x86_64
  (SSSE3/AVX2 runtime) + aarch64 NEON, little-endian only; up to 64 patterns; silently
  unavailable on no_std x86_64 unless the build enables the target features.
- **UTF-8 validation**: **simdutf8** (`basic::from_utf8`) | std `str::from_utf8`.
- **Checksums**: **crc32fast** (IEEE), **crc32c** (Castagnoli) — crc32fast PCLMULQDQ/
  VPCLMULQDQ, crc32c SSE4.2, both aarch64 CRC32, both runtime.
- **Compression**: **flate2 with `zlib-rs` + `runtime_detection` features** (opt-in —
  flate2's *default* backend is miniz_oxide; zlib-rs SIMD is runtime-dispatched only with
  `std`) | `lz4_flex` (pure Rust, safe by default; its non-default unsafe build is what
  beats C lz4 in its README); `zstd` bindings (C-side threading via `Encoder::multithread`).
- **Base64/hex/UUID codecs**: **`base64` ≥ 0.23 `Simd` engine**, **base64-simd / uuid-simd**
  (Nugine; ubiquitous, frozen at 0.8.0/2022) and **faster-hex 1.0** for hex (recommend over
  hex-simd; MSRV 1.95) | json-escape-simd for escaping, encodify and base64-turbo (young).
- **Integer parsing**: **atoi_simd** | scalar `atoi`/`btoi`.
- **Float parsing**: **std `FromStr`** | fast-float2 only for
  no_std/byte-slice/partial-parse — algorithmic (Lemire), not SIMD.
- **HTTP parsing**: **httparse** (860M DL — already SIMD/SWAR by default).
- **General text/unicode**: **stringzilla** | **bytecount** (enable
  `runtime-dispatch-simd` on x86).
- **CSV**: `csv` (writer SIMD via memchr; reader is a scalar DFA) | **simd-csv**
  (author's own caveat: gains are data-dependent).
- **XML/HTML**: `quick-xml` (memchr-accelerated read-path byte scanning **and**
  escaping; parsing logic is a scalar state machine) | simdxml (experimental). No
  SIMD HTML sanitizer found.
- **DNS zone parsing**: none found in Rust; FFI to C simdzone if that throughput is
  required.

## Regex acceleration architecture ("why is my regex path slow?")

burntsushi's regex-internals write-up, the regex-automata prefilter docs, and the regex
CHANGELOG give the decision structure behind the regex/aho-corasick/memchr rows above:

- **Literal prefilters are often worth one to two orders of magnitude**: regex-automata's
  docs call it "not uncommon for prefilter optimizations to improve throughput by one or
  two orders of magnitude". The failure mode is **ping-ponging**: a high-false-positive
  prefilter hands control back to the engine constantly and can make search *slower* than
  no prefilter.
- **Selection**: single literal → memchr `memmem` (Two-Way + rare-byte pairs); multiple
  literals → Teddy (SIMD, ported from Hyperscan) or Aho-Corasick, which "will also typically
  do better than a lazy DFA when the number of literals is extremely large (around tens of
  thousands)". Extraction heuristics are qualitative in the write-up (a "dark art"): prefer
  fewer, longer literals — e.g. a sequence that would contain a lone ASCII space is made
  infinite-repetition because that byte is "unusually common". The **background
  byte-frequency distribution** belongs to rare-byte *selection*: memmem picks its two probe
  bytes as bytes believed "rare" according to it. Neither source gives a skip-when-bad
  scoring rule; the docs' closest statement is that a prefilter "can overall make a regex
  search slower".
  https://burntsushi.net/regex-internals/ ;
  https://docs.rs/regex-automata/latest/regex_automata/util/prefilter/
- **Case-insensitive search can be FASTER than case-sensitive** (ripgrep discussion #2444,
  user-benchmarked, maintainer-explained): `rg 'pat[t ]ern'` over a 3 GB words file ran
  0.485 s with `-i` vs 1.221 s without. Folding expands the pattern into 48 five-byte
  literals that Teddy SIMD-scans (58,855 candidates), while the case-sensitive pattern's
  memchr prefilter chases a byte ('p') occurring 67.45M times. Lesson: fold at compile time
  to feed a multi-literal SIMD prefilter; a single-byte prefilter on a common byte is the
  pathological case. https://github.com/BurntSushi/ripgrep/discussions/2444
- **Contention footgun**: sharing one `Regex` across many threads (OnceLock/lazy_static)
  caused "massive slow-downs" on small haystacks. regex 1.9.5 greatly reduced this by
  sharding the internal free-list across threads with each shard's mutex on its own cache
  line. Documented user-side workarounds: `meta::Regex::search_with` (explicit state) or
  clone-per-thread, which the CHANGELOG says uses no additional memory. The `regex!` macro
  (1.13.0) removes the recompile-per-call footgun; `regex-lite` when binary size and compile
  time matter more than Unicode and speed.
  https://github.com/rust-lang/regex/blob/master/CHANGELOG.md

## Unicode/text-processing rules (ICU4X design docs, zerovec, tries)

- **Transform API shape** (ICU4X string-representation design doc): slice-in/slice-out with
  a restartable `(read, written)` return protocol plus a worst-case estimator fn; not
  iterator adaptors across FFI (their optimization relies on the compiler seeing through the
  boundary); allocate `src.len()` first and grow to worst-case only on shortfall (common case
  one allocation, worst case three). That beats C's two-pass NULL-then-size and growing a
  String.
  https://github.com/unicode-org/icu4x/blob/main/documents/design/string_representation.md
- **Zero-copy data** (zerovec, vendor benchmarks on x86_64): deserialize a vec of 100 u32 at
  14.12 ns vs 233.18 ns for `Vec` (16.5×); a 131,072-entry map at 3.74 ms vs 50.5 ms for
  HashMap (13.5×), but large-map *lookups* are ~4× slower (213 vs 51 ns). **ZeroMap for
  deserialize-heavy paths, HashMap for lookup-heavy ones.** Scalar reads cost little: summing
  100 u32 took 10.775 ns vs 8.7472 ns for `Vec`.
  https://github.com/unicode-org/icu4x/blob/main/utils/zerovec/README.md
- **Per-code-point property lookup**: binary-search range tables are the anti-pattern
  (unicode-ident's README: 7 cache lines on average per lookup, plus hard-to-predict
  branches). Two-stage tries traverse the serialized bytes with zero allocation (2 lookups
  below the fast limit, 4 above), and dtolnay's unicode-ident, a branch-free 2-level trie with
  512-bit chunks, classifies at 0.36–0.43 ns/call from 10.4 K of static storage: 4.5× to
  10.6× faster than unicode-xid (12.2 K), vendor numbers.
  https://github.com/unicode-org/icu4x/blob/main/documents/design/properties_code_point_trie.md ;
  https://github.com/dtolnay/unicode-ident
- **Fast paths fuse into the mandatory pass** (mechanisms read from the crate sources; no
  vendor numbers): unicode-bidi's `compute_initial_info` tracks a per-paragraph `is_pure_ltr`
  flag during the BidiClass scan it must do anyway, and `compute_bidi_info_for_para` returns
  before the UAX#9 resolution passes when the paragraph is LTR and pure. unicode-normalization's
  early-out is its exported quick-check API (`is_nfc_quick`/`is_nfd_quick`/… returning
  `IsNormalized`). The crates' docs give no quick-check-vs-full-normalization cost ratio, so
  don't quote one.
  https://github.com/servo/unicode-bidi ;
  https://github.com/unicode-rs/unicode-normalization
- **Normalization and case folding with SIMD exist, but only in young crates** (crates.io
  checked 2026-11-05). memchr has no case-insensitive code, simdutf's SIMD targets validation
  and transcoding, and in the mainstream search stack regex's fold + Teddy prefilter (above)
  is the folding×SIMD mechanism to reach for. **simd-normalizer** 0.1.1 (created 2026-04-25,
  4.07K downloads, Apache-2.0) is pure-Rust normalization *and* simple case folding (plus
  UTS#39 confusables, Turkish/Azerbaijani locales, a fused NFKC+fold+skeleton pipeline): it
  scans 64-byte chunks to skip passthrough regions and handles the rest in scalar code,
  x86_64 SSE4.2/AVX2/AVX-512 + NEON + wasm simd128, **runtime dispatch only on x86_64 with
  `std`** (compile-time elsewhere — mind the golden rule), Unicode 17 tables, no_std,
  differentially fuzzed against unicode-normalization and ICU4X. Its README says it "pulls
  ahead dramatically on ASCII / Latin-1 / already-NFC inputs" while dense combining-mark or
  CJK inputs stay on the scalar path. **xxutf-rs** 0.2.0 (created 2026-06-16, 74 downloads)
  is an FFI wrapper over the C/Zig-built xxUTF (https://github.com/dzfrias/xxUTF; trait API
  `.nfc()/.nfd()/.case_fold()`, Cow-borrowing, streaming, fuzz-tested, Unicode 17, alpha,
  vendor-benched on a NEON machine against ICU4C). Both are young: benchmark on your payload
  mix before adopting.
  https://github.com/DevExzh/simd-normalizer ,
  https://crates.io/crates/simd-normalizer ,
  https://github.com/dzfrias/xxutf-rs ,
  https://crates.io/crates/xxutf-rs
