---
name: rust-simd-crates
description: Adopt an existing SIMD-accelerated Rust crate instead of hand-writing kernels. Covers JSON, hashing, compression, UTF-8, base64/hex, CRC, FFT, BLAS, crypto, image/audio codecs, and search, plus runtime-vs-compile-time dispatch traps and serde_json migration.
---

# Rust SIMD Crate Adoption — Adopt Before Writing Kernels

Prefer runtime-dispatched, stable-Rust crates (`memchr`, `aho-corasick`, `simdutf8`, `simd-json`, `blake3`, `crc32fast`, `flate2`+`zlib-rs`) over hand-written kernels.

## Routing
| User asks about | Route to |
|---|---|
| Swapping in an accelerated crate or picking `wide`/`pulp`/`fearless_simd`/`rten-simd` | **stay here** |
| Autovectorization diagnosis, `core::arch`, multiversioning, writing kernels | `rust-simd-kernels` |
| Generic "make this faster", profiling, PGO/BOLT | `rust-superopt` |
| `rayon`, thread pinning, false sharing, NUMA, hashmap hasher choice | `rust-parallel-cache` |
| Roaring bitmaps, rank/select, compact integer sets | `rust-succinct-structures` |
| Wire/serialization format choice, HTTP/gRPC stack | `rust-service-comms` |

## The golden dispatch rule
1. **Prefer runtime-dispatched, stable-Rust crates.** Never require nightly for a crate swap.
2. **Never ship `-C target-cpu=native`** — binaries crash on older CPUs.
3. **Watch compile-time-only crates** (require build-flag control on x86_64):

| Crate | Dispatch | Consequence without flags |
|---|---|---|
| `sonic-rs` | Compile-time only | Needs `avx2` + `pclmulqdq` + `sse2` (`x86-64-v3` misses `pclmulqdq` → silent scalar fallback!) |
| `xxhash-rust` | Compile-time only | Sits at SSE2 on default x86_64 (`xxh3` AVX2/AVX-512 need target flags) |
| `glam` / `wide` | Compile-time only | Sits at SSE2/NEON; `wide` cannot mix with `multiversion` |
| `atoi_simd` | Compile-time only | Falls back to scalar without target-feature flags |
| `ahash` (AES path) | Compile-time only | Needs `target_feature = "aes"` (`runtime-rng` only seeds keys) |
| `jiter` | Compile-time baseline | Capped at SSE2/NEON (no flags needed, no AVX2) |

4. **Silent-degradation traps (check before shipping)**:
   - `flate2` with `default-features = false, features = ["zlib-rs"]` disables `zlib-rs/std` and turns off x86 AVX2/PCLMULQDQ detection! Always include `"runtime_detection"`:
     ```toml
     flate2 = { version = "1", default-features = false, features = ["zlib-rs", "runtime_detection"] }
     ```
     Verify `zlib-rs feature "std"` via `cargo tree -e features -i zlib-rs`.
   - `memchr` and `aho-corasick` under `no_std` on x86_64 lose runtime AVX2/Teddy detection.
   - `bytecount` on x86_64 needs the opt-in `runtime-dispatch-simd` feature.
   - `base64` 0.23.1 exposes `base64::engine::simd::Simd` with `std` and `simd-unsafe` on x86-64/AArch64. The scalar `general_purpose` engines remain available. Match the existing alphabet, padding and trailing-bit rules, using `Simd::standard(PAD)` or `Simd::url_safe(NO_PAD)` only for those exact dialects and `GeneralPurpose` for unsupported targets or custom alphabets. Check your lockfile before choosing the API. [Base64 0.23.1 API](https://docs.rs/base64/0.23.1/base64/engine/simd/struct.Simd.html)
   - `httparse` under `no_std` disables SIMD in `build.rs`.

## Horizontal SIMD: metadata filtering
`std::collections::HashMap` (`hashbrown` SwissTable) already uses SIMD over **metadata**, not payloads: 1-byte H2 tags are probed 16 at a time via SSE2 (`_mm_cmpeq_epi8` + `_mm_movemask_epi8`) or 8-byte NEON groups. Hasher and concurrent-map selection live in `rust-parallel-cache`.

## Quick-pick table (details in `references/`)
| Category | First choice | Alternative / caveat |
|---|---|---|
| JSON | `simd-json` (runtime dispatch, `&mut` input) | `sonic-rs` (serde drop-in, compile-time `avx2`+`pclmulqdq`; `lazyvalue` partial access) |
| Byte / multi-pattern | `memchr` (or `bstr`), `aho-corasick` (Teddy <=64 patterns) | `regex` activates `memchr`/Teddy prefilters when patterns contain literals |
| UTF-8 validation | `simdutf8` (`basic::from_utf8`) | Recheck errors with `std::str::from_utf8` when callers require its exact error type and offsets. |
| Crypto hash | `blake3` (+`rayon` feature) | `blake2b_simd`/`blake2s_simd` (100% stable, runtime); not a password KDF |
| Non-crypto hash | `xxhash-rust` (xxh3, compile-time, BSL-1.0) | `highway` (keyed, runtime); `ahash` (AES compile-time); `HashMap` uses SIMD metadata |
| Checksums | `crc32fast` (IEEE), `crc32c` (Castagnoli) | `crc-fast` (generic CRC-16/32/64); `simd-adler32` (already in `png`/`miniz_oxide`) |
| Symmetric crypto | RustCrypto `aes`, `chacha20`, `poly1305`, `sha2` | `aes` runtime-scales to VAES; `rustls` defaults to `aws_lc_rs` |
| Compression | `flate2` + `["zlib-rs", "runtime_detection"]` | `lz4_flex` (safe default; unsafe path ties scalar C); `zstd` (C SIMD + `zstdmt`) |
| Base64 / hex / UUID | `base64` >= 0.23 `Simd` engine, `uuid-simd`, `faster-hex` | `json-escape-simd` / `escape-simd`; `encodify`, `base64-turbo` (young) |
| Int / float / HTTP | `atoi_simd` (compile-time), **std `FromStr`** (floats), `httparse` (SIMD/SWAR default) | `fast-float2` is algorithmic scalar, not SIMD |
| General text / CSV / XML | `stringzilla`, `bytecount` (`runtime-dispatch-simd`), `quick-xml` (`memchr` scan) | `csv` (writer SIMD only; `simd-csv` data-dependent); no SIMD HTML sanitizer |
| FFT / Linear algebra | `rustfft` (via `FftPlanner` — bypassing disables SIMD!), `faer` (`pulp`) | `phastft` (`fearless_simd`); `matrixmultiply` (under `ndarray`/`nalgebra`); `apple-accelerate` / `blas-src` |
| Fuzzy / argmin / ML | `frizbee`, `argminmax` (branchless), `rten` / `candle` (`gemm`) | `turbovec` (young, single-maintainer); `gemm` uses `MixedSimd<f16, f16, f16, f32>` |
| Media (image/video/audio) | `zune-jpeg` (via `image`; set `opt-level=3` in dev), `jxl-oxide`, `symphonia` (`opt-simd`) | `fast_image_resize`; `rav1e` (NASM asm); `audio-blocks` + `no_denormals` |

## Mixed-precision crates: storage != compute dtype
CPU inference crates store narrow (`f16`/`bf16`/`int8`) and compute wide (`f32`/`int32`):
- **`gemm`**: `MixedSimd<f16, f16, f16, f32>` (`f16` operands, `f32` accumulator).
- **`rten`**: upconverts `f16` at load; `int8` GEMM dispatches to Arm SDOT / x86 VNNI / AVX2 / WASM (pre-VNNI x86 needs 7-bit range-reduced quantization to avoid `VPMADDUBSW` saturation).
- **`half`**: `f16`/`bf16` storage + vectorized slice conversions (runtime detection needs `std`).
- **`candle` / `burn-flex`**: delegate `f16` matmul to `gemm` (`burn-flex` uses `gemm` + `macerator`).

## Do NOT recommend (premise corrections)
- **`simdzone`**: C library (NLnetLabs), not Rust; no SIMD DNS zone parser in Rust.
- **`fast-float2` / `lexical` / `fastdate` / `rapidhash` / `ammonia` / `lol_html` / `geo`**: scalar/algorithmic (no arch SIMD intrinsics; `lol_html` uses `memchr` only).
- **`faster` / `arrow2` / `packed_simd_2`**: abandoned/archived (`packed_simd2` is not published).
- **`vek`**: scalar `#[repr(C)]` on stable; SIMD is nightly-only.
- **`simdeez` / `thermite` / `magetypes` / `aprender-*`**: flagged as AI-driven or buggy (`simdeez#131`); avoid or audit source carefully.
- **`varint-simd`**: dormant; `prost` unrolled scalar decode (~1.74 GB/s) tied it in macrobenchmarks.
- **`safe_arch`**: compile-time substrate for `wide`, not for application code.
- **`intel-mkl-src` / `ispc` / `hora`**: stale or niche external-toolchain deps.
- **No pure-Rust SIMD found for**: DNS zone parsing, URL parsing (`ada-url` binds C++), HTML sanitization, general date parsing (`packedtime-rs`/`rfc3339-fast` are compile-time RFC 3339), integer formatting (`itoa`).

## Workflow: benchmark & migrate
1. **Benchmark on your own payloads** (criterion A/B in release mode per `rust-superopt`): vendor numbers don't guarantee wins on small haystacks (`memchr::memmem` drops to Rabin-Karp) or different doc shapes.
2. **Regex**: put literals in patterns so `memchr`/Teddy prefilters engage; avoid high-FP ping-pong; case-insensitive (`-i`) can beat case-sensitive when folding feeds Teddy; use `search_with` or clone `Regex` per thread to avoid contention.
3. **Migrate**: follow `references/json-migration.md` for `simd-json` (`&mut [u8]`, `Buffers` reuse, `Deserializer::algorithm()`) or `sonic-rs` (`.cargo/config.toml` with `+pclmulqdq`). Keep the scalar crate as a dev-dep parity oracle for edge payloads.

## Browser-scale fleet evidence
- **`image-png`** is Chromium's default PNG decoder (`simd-adler32` + `crc32fast`, SSE2-baseline decode).
- **`zune-jpeg`** is `image`'s default JPEG decoder (`opt-level = 3` in dev builds).
- **`jxl-rs`** is Chrome/Firefox's JPEG XL decoder (requires `unsafe` safety comments + non-author review).
- Always profile before blaming crypto crates (`sha2` hardware flags or `flate2` `runtime_detection` often explain >50% CPU hotspots).

## When to stop adopting crates and drop to kernels
If no crate in the tables above fits and profiling (`rust-superopt`) confirms the loop is compute-bound:
- First try autovectorization rewrites (`slice::as_chunks`, `algebraic_add`) via `rust-simd-kernels`.
- Then choose a stable portable-SIMD layer (`pulp`, `fearless_simd`, `wide`, `rten-simd`) from `references/crates-numeric-media.md` and author the kernel in `rust-simd-kernels`.

## Quick checklist before shipping a crate swap
- [ ] Name the resolved crate version, enabled features, supported CPU targets, and fallback when proposing the dependency change. Compile the intended feature combinations and identify the documented API for that release.
- [ ] Inspect the resolved feature graph with `cargo tree -e features`, then confirm the hot path via optimized assembly and sampling or a backend diagnostic. When supported, run the same portable binary on an older CPU or restricted VM to exercise the fallback.
- [ ] No `-C target-cpu=native` in release configs.
- [ ] Criterion A/B on short inputs, inputs near vector-width boundaries, and representative bulk inputs in `--release`. Compare valid and rejected inputs separately.
- [ ] Compare the actual accelerated and prior implementations on valid and invalid inputs. Include short and vector-width boundaries and compare returned error variants/offsets when callers depend on them. For chained decoding/validation, also test the combined public API.
- [ ] Keep the optimized path only where the full operation wins, including dispatch, allocation, and output construction. An owned text API can return `String::from_utf8(decoded)` directly while preserving its owned error payload. Compare that baseline before introducing a separate UTF-8 pass.

## Reference files
- `references/crates-text-parsing.md` — full text/parsing/codec matrix, Nugine vs newer codecs, regex prefilters, Unicode/ICU4X patterns.
- `references/crates-numeric-media.md` — explicit-vector crates, math/hashing/crypto/TLS/compression/media/ML, Apple Accelerate, rayon pairing.
- `references/json-migration.md` — `serde_json` → `simd-json` / `sonic-rs` API deltas, feature flags, buffer reuse, migration checklist.
