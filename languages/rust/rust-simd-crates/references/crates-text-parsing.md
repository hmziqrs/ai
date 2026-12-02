# SIMD Crates — Parsing, Serialization, Text

Golden rule: prefer runtime-dispatched stable crates; `sonic-rs`, `atoi_simd`, and `sonic-number` require build flags on x86_64.

## Text, parsing, & checksum crates
| Crate | Accelerates | Dispatch | Key gotchas |
|---|---|---|---|
| `simd-json` | JSON DOM/serde | Runtime AVX2/SSE4.2/NEON | Takes `&mut [u8]`; own `Value` types; `with_buffers` reuse; `Deserializer::algorithm()` |
| `sonic-rs` | JSON serde + `lazyvalue` | **Compile-time only** | Needs `avx2`+`pclmulqdq`+`sse2` (`x86-64-v3` misses `pclmulqdq` → silent fallback!) |
| `jiter` | Iterable JSON | Baseline compile-time | SSE2/NEON width-capped; no AVX2 |
| `memchr` / `bstr` | Byte/sub-pattern | Runtime AVX2 (`std`), NEON | `memmem` drops to Rabin-Karp on tiny haystacks; `no_std` loses AVX2 detection |
| `aho-corasick` | Multi-pattern (Teddy) | Runtime SSSE3/AVX2, NEON | `<= 64` patterns; `no_std` x86_64 silently disables Teddy |
| `regex` | Regex matching | Prefilters (`memchr`/Teddy) | Put literals in patterns; avoid high-FP ping-pong; `search_with` or clone per thread |
| `simdutf8` | UTF-8 validation | Runtime AVX2/SSE4.2, NEON | `basic::from_utf8`; avoid `opt-level="z"` (blocks inlining) |
| `smoothutf8` | Short UTF-8 | SWAR default; `simdutf8` opt | Wins on `<= 32 B` ASCII; `x86-64-v3` adds compile-time AVX2 prefix |
| `simd_cesu8` | CESU-8 / Modified UTF-8 | **Nightly-only SIMD** | Stable uses scalar SWAR |
| `simdutf` | UTF transcode+validate | C++ bindings | Pick when transcoding, not just validation |
| `crc32fast` / `crc32c` | CRC-32 IEEE / Castagnoli | Runtime (`std`) | `crc32fast` uses PCLMULQDQ/VPCLMULQDQ; `crc32c` auto-enables aarch64 CRC on rustc >= 1.80 |
| `flate2` + `zlib-rs` | DEFLATE/zlib/gzip | Runtime **only with `std`** | Must enable `["zlib-rs", "runtime_detection"]`; omitting `runtime_detection` disables x86 SIMD |
| `httparse` | HTTP/1.x parsing | Runtime AVX2/SSE4.2/NEON/SWAR | Already SIMD/SWAR by default; `no_std` disables SIMD |
| `quick-xml` | XML pull parser | `memchr` byte scanning | Scalar state machine + `memchr` skip/escape |
| `csv` / `simd-csv` | CSV | Writer `memchr` / runtime SIMD | `csv` reader is scalar DFA; `simd-csv` gains are data-dependent |
| `bytecount` | Byte/UTF-8 count | Opt-in `runtime-dispatch-simd` | No default features on x86_64; unconditional on aarch64/wasm |
| `stringzilla` | General text/sort/hash | C lib + Rust crate | Strongest general-text SIMD pick |
| `frizbee` | Fuzzy search (FZF) | Runtime CPUID + NEON | Multi-pattern SIMD Smith-Waterman |
| `atoi_simd` | Integer parsing | **Compile-time only** | Needs target-feature flags or falls back; floats use std `FromStr` (`fast-float2` is scalar) |
| `sliceslice` | Substring search | Unsafe AVX2 (`no` detection) | Prefer `memchr::memmem` unless managing dispatch yourself |

## Codecs (Base64, Hex, UUID, Escaping)
- **Incumbent (`base64` >= 0.23)**: select the SIMD engine explicitly (existing `general_purpose` engines stay scalar):
```rust
use base64::{engine::general_purpose::PAD, engine::simd::Simd, Engine};
let engine = Simd::standard(PAD); // runtime AVX2/NEON with scalar fallback
```
- **Nugine family** (`base64-simd`, `uuid-simd`, `hex-simd`): frozen since 2022 (`0.8.0`), heavy `unsafe`; `uuid-simd` remains unmatched for UUID parse/format.
- **Newer codecs**: `faster-hex` 1.0 (MSRV 1.95, fuzzed, recommended over `hex-simd`), `json-escape-simd` / `escape-simd`, `encodify` (MIME/Base64/32), `base64-turbo` (Kani-verified, young).
- **No SIMD integer formatting (`itoa`) crate** on crates.io (port Lemire's AVX-512 IFMA `madd52` reciprocal-power-of-10 technique if needed).

## Negative results (premise corrections)
- **DNS zone parsing**: `simdzone` is C (NLnetLabs), not Rust; no SIMD DNS zone parser in Rust.
- **URL parsing**: `url` and `fluent-uri` have no arch code; `ada-url` binds C++ Ada (SSSE3/NEON/RVV); `sorug` is immature SWAR+memchr.
- **HTML sanitization**: `ammonia` and `lol_html` have no arch SIMD (`lol_html` uses `memchr` only); `bubble-bath`'s `simd` only turns on `bytecount`. SIMD lives in escaping (`v_htmlescape`, `html-escape-simd`).
- **Date parsing**: `chrono`, `jiff`, `time`, `fastdate` are scalar; `packedtime-rs` / `rfc3339-fast` are compile-time RFC 3339 only.
- **Geometry**: `geo` has no arch code; `pathfinder_geometry` uses `pathfinder_simd` (unmaintained since 2020).

## Regex & Unicode/text-processing rules
- **Regex prefilters**: single literal → `memchr` (`memmem`); multiple → Teddy/Aho-Corasick. Case-insensitive (`-i`) can *beat* case-sensitive when folding expands a common-byte `memchr` scan into a multi-literal Teddy scan.
- **Regex contention**: sharing one `Regex` across threads on small haystacks can contend on its internal pool (mitigated in 1.9.5+, or use `meta::Regex::search_with` / clone per thread). Use `regex!` macro to avoid recompiling; `regex-lite` for smaller binary size.
- **Unicode patterns (ICU4X / `zerovec` / `unicode-ident`)**:
  - Use restartable slice-in/slice-out transforms `(read, written)` + worst-case estimator, allocating `src.len()` first (1 alloc common case, 3 worst case).
  - `ZeroMap` beats `HashMap` ~13.5× on deserialization, but lookups are ~4× slower — pick by hot path.
  - Use 2-stage codepoint tries (`unicode-ident` style) instead of binary-searched range tables (~7 cache lines/lookup).
  - Fuse fast-path checks (`is_pure_ltr` / `is_nfc_quick`) into the mandatory scan.
  - `simd-normalizer` (x86_64 runtime `std`) and `xxutf-rs` (C/Zig FFI) exist for SIMD normalization/case-folding, but are young — benchmark on your text mix.

## Tier-2 2026 text crates (niche, unvetted)
`utf16-simd` (UTF-16→UTF-8 escaping), `xutf` (UTF-8/16/32 transcoding + BOM), `simd-utf16-len`, `memspan` (lexer byte-class scanning), `simdsieve` (prefiltering), `zlob` (SIMD glob matching), `fff-search`.
