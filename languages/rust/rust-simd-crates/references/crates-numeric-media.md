# SIMD crates — numeric, hashing, crypto, compression, ML, media

Crate data from the crates.io API, 2026-11-05. Source-level claims were re-grepped that day
from the published tarballs for the crates named with a current version; a few details
(marked) still rest on the original research. **No benchmarks were run — perf numbers are
vendor-reported or attributed inline.**

Golden rule applies: runtime-dispatched stable crates first; compile-time crates
(xxhash-rust, glam, wide, ahash's AES path) require build-flag control; native builds of
anything are non-distributable.

## Explicit-vector crates as dependency picks

Pick-a-crate guidance only — writing kernels with these belongs to
**rust-simd-kernels**.

| Crate | Latest / DLs | Dispatch | Pick guidance |
|---|---|---|---|
| `wide` 1.7.1 (2026-09-14) | 91.9M / 27.5M | **build-time only** — README: runtime detection and crates like multiversion "do not work with `wide`"; x86 defaults SSE2; wasm needs `+simd128` | "near drop-in replacement for std::simd"; explicit MSRV policy (1.89); lowest friction **when you control build flags**; depends on safe_arch on x86 and on bytemuck |
| `pulp` 0.22.3 (2026-06-20) | 35.9M / 17.6M | **runtime** (`Arch::new().dispatch(...)`); `WithSimd` trait; `with_simd` macro (`macro` feature, pulp-macro dep) | Powers **faer** (faer pins pulp 0.22.2 with `x86-v3` default; `x86-v4` only inside faer's `nightly` feature; rayon optional but **on by default**) — runtime dispatch proven in production; sparsely documented (say "sparsely documented", not a number) |
| `fearless_simd` 1.2.0 (2026-10-25) | 13.7M / 10.8M | one-time `Level` token; optional `#[simd]` macro for multiversioning | Linebender; all-in-one; MSRV 1.89. **COI caveat**: Shnatsel's [2026 survey](https://shnatsel.github.io/state-of-simd-rust-2026/) recommends it and its author is now a maintainer (disclosed in the article's opening) — present alongside pulp, let the user's benchmark decide. Third-party adoption evidence: memchr-n, whose author reports it beating memchr (BurntSushi/memchr#241), and PhastFT. Per the survey, multiversioning "is controlled by whoever builds the final binary" — an end-user-build-flags property that matters for library authors |
| `rten-simd` 0.27.0 (2026-10-02) | 2.15M / 1.03M | runtime dispatch aarch64-NEON → x86_64 AVX-512 → AVX2(+fma,f16c) → wasm simd128 → generic, as a `SimdOp` trait | **Manual multiversioning on stable Rust; the recommended stable alternative to pulp for CPU kernels** ("inspired by" Google's Highway and pulp; MSRV 1.94, edition 2024). Notable: it re-checks AVX-512 on macOS via `sysctlbyname` because `is_x86_feature_detected!` can false-negative there |
| `simdeez` 3.0.1 (2026-03-25) | 306K / 36K | runtime `simd_runtime_generate!` + compile-time | **Avoid** — the 2026 survey calls development primarily AI-driven and "disconcertingly buggy"; simdeez#131 (tests check ULP≤35, not ≤3.5) is open since 2026-08-31 |
| `vek` 0.17.2 (2025-09-23) | 1.30M / 129K | **none ever** (on stable) | On **stable**, vek is `#[repr(C)]` structs with macro-generated per-lane scalar ops relying on autovectorization — no runtime detection, no core::arch intrinsics anywhere in src/. Real SIMD only on **nightly + non-default features** (`repr_simd`, `platform_intrinsics`). Treat as convenience 2D/3D math, not a SIMD toolkit |
| `safe_arch` 1.2.0 (2026-08-14) | 90.6M / 27.1M | **compile-time `#[cfg]` only** | **Alive** and deliberate: its README rules out runtime detection ("this crate is not for you") and everyday use (an "unopinionated" middle layer "that just provides the safety"). Fine as `wide`'s substrate; wrong pick for application code. https://github.com/Lokathor/safe_arch |

Survey exclusions to mirror: the 2026 survey excludes `magetypes` (0.9.30, 295K DL),
`simdeez`, and `thermite` as primarily AI-driven, and `jxl_simd`/`pathfinder_simd` as "not
intended for a general audience". Its "disconcertingly buggy" applies to simdeez and
thermite, not magetypes. One informed author's judgment, not a measurement.

**Adoption evidence for the dispatch crates** (GitHub code search over Cargo manifests,
2026-11-05): `fearless_simd` → mullvad/mullvadvpn-app (`tunnel-obfuscation`), linebender/vello
(`vello_common`), DioxusLabs/blitz, ntsc-rs/ntsc-rs, LaurenzV/hayro; `wide` → kornia/kornia-rs
(`wide = "1.4"`) and open-spaced-repetition/fsrs-rs (`wide = "1.7"`; **the FSRS scheduler inside
Anki**). `pulp` shows up in elodin-sys/elodin, adobe/trustmark, and contentauth/c2pa-js only
through `Cargo.lock`, so as a transitive dependency, not a direct pick.

**Discovery warning**: rust-unofficial/awesome-rust lists sonic-rs, simd-json, stringzilla,
NumKong, and turbovec but none of fearless_simd, wide, pulp, rten-simd, argminmax, or
matrixmultiply, and awesome-simd's only Rust entry is the dead `faster`. The live discovery
channel is `gh api "search/repositories?q=topic:simd+language:rust&sort=updated"`.

## Hidden mainstream SIMD and other picks (perf numbers are vendor-reported)

| Crate | What it accelerates | Dispatch / DLs total / recent | Why it matters |
|---|---|---|---|
| **simd-adler32** 0.3.10 | Adler-32 | Runtime AVX2/SSSE3/SSE2 + NEON + wasm; **AVX-512 only with the crate's nightly-only `nightly` feature**; 510M / 193M | Already in the png/DEFLATE stack: fdeflate 0.3.7 requires it, and `png` 0.18 and flate2's `rust_backend` both turn on miniz_oxide's optional `simd` feature; optional in zune-inflate, zopfli, zarrs, yara-x. Vendor 33.3 GiB/s vs 1.92 for `adler32` (100 KB, i5-8300H). You likely already ship it. https://github.com/mcountryman/simd-adler32 |
| **matrixmultiply** 0.3.11 | GEMM | Crate description: "Detects and uses SIMD features on x86/x86-64 and AArch64 transparently"; microkernel strategy, optional threading; 164M / 38.0M | ndarray 0.17 and burn-ndarray require it, and nalgebra 0.35 enables it through `std`. If you use ndarray without BLAS, your matmuls already ride it. https://github.com/bluss/matrixmultiply/ |
| **simba** 0.10.2 | SIMD algebra abstractions | 85.7M / 16.8M | Sits under nalgebra, parry2d/3d, and rapier3d, the dimforge physics stack. Only a dev-dependency of faer 0.24.4. https://github.com/dimforge/simba |
| **crc-fast** 1.10.0 | generic CRC-16/32/64 (all Rocksoft-model variants incl. non-reflected) | Runtime: aarch64 PMULL, x86/x86_64 PCLMULQDQ up to AVX-512 VPCLMULQDQ, table fallback; 74.7M / 33.5M | README: can exceed 100 GiB/s, up to >220× the `crc` crate (vendor). aws-smithy-checksums (AWS SDK) and minio require it; optional in object_store and uucore (coreutils). The pick when you need CRC variants beyond IEEE/Castagnoli. https://github.com/awesomized/crc-fast-rust |
| **blake2b_simd / blake2s_simd** 1.0.5 | BLAKE2b/2s | "100% stable Rust", dynamic CPU detection; 62.5M / 9.87M and 24.1M / 2.15M | halo2_proofs, rust-argon2, and jwt-simple require blake2b_simd; optional in pasta_curves. Its author, Jack O'Connor, also co-authored blake3. The pick when the format requires BLAKE2. https://github.com/oconnor663/blake2_simd |
| **gearhash** 0.1.4 | GEAR rolling hash → FastCDC content-defined chunking | Runtime SSE4.2/AVX2 on x86_64, NEON on aarch64; 2.51M / 1.50M | The CDC/dedup niche's SIMD primitive (xet-data and leyline-cdc require it). https://github.com/srijs/rust-gearhash |
| **argminmax** 0.7.1 | argmin + argmax in ONE pass | Runtime SSE/AVX/AVX-512/NEON (32-bit ARM NEON needs nightly); 17.0M / 3.73M; MSRV 1.89 | README: the SIMD inner loop "contains **no if checks**", so runtime does not depend on data order; f16/bf16/uints via bitwise conversion to ordered integers (f16 and bf16 need the `half` feature); ndarray and arrow adapters; Polars requires it (polars-utils, polars-ops, on the 0.6 line). https://github.com/jvdd/argminmax |
| **fast_image_resize** 6.1.0 | image resizing | per-pixel-format SSE4.1/AVX2/NEON/wasm32; 23.7M / 6.75M | Flags a toolchain gotcha in its README: **Rust 1.95/1.96 LLVM wasm32-SIMD128 regression (rust-lang/rust#157456)** affecting U8x4 alpha division — check your toolchain before blaming the crate. https://github.com/cykooz/fast_image_resize |
| **vello_cpu** 0.3.0 | 2D rendering | "CPU-only renderer optimized for multithreading and SIMD" (fearless_simd via vello_common; rayon behind the optional `multithreading` feature); 10.0M / 7.88M | Vello's README calls it the "most mature choice" among its renderers: the flagship SIMD + multithreaded exemplar (Linebender). https://github.com/linebender/vello |
| **oxiblas-core** 0.2.2 | BLAS/LAPACK | core::arch AVX-512/AVX2+FMA/SSE + NEON, `is_x86_feature_detected!` in `src/simd.rs`, BLIS-style blocking, optional rayon; 661K / 311K | Pure-Rust BLAS/LAPACK for SciRS2 — young but real hand-written-intrinsics LAPACK. https://github.com/cool-japan/oxiblas |
| **reed-solomon-simd** 3.1.0 | Reed-Solomon erasure coding | Runtime AVX2/SSSE3 on x86(-64), NEON on AArch64; O(n log n), based on Leopard-RS; 2.46M / 599K | The SIMD RS-codec pick. https://github.com/AndersTrier/reed-solomon-simd |
| **numkong** 7.8.7 | 2,000+ numeric kernels — incl. **AMX & SME**, 4-bit ints / 6-bit floats, x86/Arm/RISC-V/LoongArch/Power/WASM | Kernels are C built by `build.rs` through `cc`, so it needs a C toolchain, with run-time dispatch per its README; 385K / 261K (created 2026-03) | Ash Vardanian; validated against 118-bit extended-precision baselines; f16→f32 / i8→i32 accumulator promotion vs NumPy overflow. The broadest AMX/SME kernel set found (gemm's `experimental-apple-amx` and `amx-sys` are the other routes). The `ashvardanian/SimSIMD` GitHub repository now redirects to NumKong; the `simsimd` crate last released 6.5.16 on 2026-03-07 (2.01M recent). Vendor claims unverified. https://github.com/ashvardanian/NumKong |
| **cfavml** 0.3.0 | portable vector ops, no_std + no-alloc | AVX2, AVX2+FMA, NEON; AVX-512 nightly only; 12.5K / 659 | Minimal-dependency alternative to wide/pulp when footprint is the constraint, but quiet: last release 2024-08-21, last push 2025-01-18, 3★. https://github.com/ChillFish8/cfavml |

Tier-2 image/media 2026 wave (descriptions are the crates' own, not vetted here): `garb` 0.2.8
(pixel-format conversion), `zenyuv` 0.1.3 (YUV↔RGB BT.601/709/2020), `blazediff` 7.0.0
(block-based diff), `fast-ssim2` 0.9.1, `libjpeg-turbo-rs` 0.9.0 (pure-Rust libjpeg-turbo
reimplementation, "No C dependencies"), `sonora-simd` 0.2.0 (SIMD layer for WebRTC audio
processing), `winarm-cpufeatures` 0.1.2 (**fills the Windows-on-Arm gap in
`is_aarch64_feature_detected!`** — pairs with the kernels skill's detection matrix). Not SIMD
yet, despite the company: `rust_h265` 0.4.1 (495K recent, pure-Rust HEVC; its README says "no
hand-written SIMD yet", 1.5–1.6× slower than single-threaded FFmpeg).


## Math and linear algebra

- **glam 0.34.2** (179M DL; released 2026-11-01; MSRV 1.85):
  Vec3A/Vec4/Quat/Mat3A/Mat4/Affine* use 128-bit SIMD storage on
  x86/x86_64/wasm/aarch64-NEON. **Compile-time features only** (SSE2 default x86_64, NEON
  default aarch64, wasm needs `+simd128`); `core-simd` feature = nightly portable_simd;
  **the `fast-math` feature no longer exists in 0.34** (no-op in late 0.33), so remove it
  from manifests. Its changelog calls 0.34.0 the final breaking pre-1.0 release.
- **faer 0.24.4** (5.54M DL): kernels are `pulp::WithSimd` closures launched via
  `T::Arch::default().dispatch(...)` (verified across triangular_solve/qr/svd/
  householder/cholesky in the original research); pulp 0.22.2 with x86-v3 default; GEMM
  supply leans on **private-gemm-x86 0.1.22** (3.67M DL, x86_64-only dep) beside gemm
  0.19.0/nano-gemm 0.2.2 — faer's x86 GEMM is increasingly a prebuilt private kernel. Crate
  metadata lists **codeberg.org/sarah-quinones/faer**; github.com/sarah-quinones/faer-rs is
  also live (pushed 2026-10-22). faer's rayon is **default-on**.
- **rustfft 6.4.1** (35.2M DL; **maintained repo is ejmahler/RustFFT** — awelkie/rustfft
  is the stale 2021 original): planner-based **runtime cascade** AVX+FMA → SSE → NEON →
  WASM-SIMD → scalar (src/plan.rs:73 onward); AVX planner requires runtime `avx`+`fma`;
  AVX2 optional, unlocking radix 5/7/11 (original research); **no AVX-512 path** (only a
  source `todo`); per-ISA planners are public so users can force or refuse SIMD.
  **Critical gotcha: "bypassing the planner will disable all AVX, SSE, Neon, and WASM SIMD
  optimizations."** Sizes `2^n * 3^m` fastest; no threading — parallelize across FFTs
  yourself. Butterflies are code-generated. `realfft` 3.5.1 wraps it and forwards its SIMD
  features.
- **phastft 0.4.1** (2026-07-31): fearless_simd-0.5-based, unsafe-forbidden FFT for
  power-of-two sizes; 13.2K DL total, ~2K/month, young but clean — the second real
  fearless_simd adoption after memchr-n. It moved std::simd → fearless_simd specifically to
  reach stable Rust.
- **rubato** 5.0.1 is where audio-resampling SIMD lives (AVX/SSE/NEON sinc interpolators;
  its default `fft_resampler` rides rustfft via realfft).
- **geo 0.33.1 has no arch code** (robust/earcut/spade/i_overlay deps) — it leans on
  adaptive-precision predicates rather than vectorization. Don't generalize to all geometry
  crates: `pathfinder_geometry` 0.5.1 (22M DL, last release 2020) is built on
  `pathfinder_simd`. **thermite** — crates.io latest is **0.2.1** (2026-08-13; 2.9K DL; MSRV
  1.95; portable numeric/special-function kernels, autodiff/double-double companions), and
  its README says the x86_v4 AVX-512 backend is "Not implemented". The repo's workspace is
  at an unpublished 0.3.0 whose README reports AVX-512 tiers validated under Intel SDE
  emulation. The 2026 survey excludes it as AI-driven and "disconcertingly buggy".

## Hashing and checksums

- **blake3 1.8.7** (219M): SSE2/SSE4.1/AVX2/AVX-512/NEON/WASM, runtime on x86 via
  the cpufeatures crate (platform.rs: AVX512 > AVX2 > SSE4.1 > SSE2 > portable);
  NEON/wasm compile-time-assumed. **`rayon` feature** → `update_rayon`/
  `update_mmap_rayon` via tree-join (rayon-core dep) — the model example of
  SIMD-within-chunk + rayon-across-chunks. Default x86 backend is Samuel Neves'
  assembly compiled via cc (auto-falls-back to pure Rust with no C compiler);
  `prefer_intrinsics`/`pure` stay C-free. Not a password KDF.
- **xxhash-rust 0.8.19** (134M): xxh3 SSE2 (default x86_64)/AVX2/AVX512/NEON/wasm —
  **all detection compile-time** (README: "user is encouraged to enable these
  accelerations"); prefer one-shot over streaming; **BSL-1.0 license**, not MIT/Apache.
- **highway** 1.3.0 — keyed non-crypto, runtime SSE4.1/AVX2, NEON (NeonHash); poor
  for <100-byte payloads.
- **ahash** 0.8.12 (885M) — the hashmap pick, but the AES path is **compile-time only**
  (`target_feature = "aes"`). `runtime-rng` only seeds keys, and there is no CPU detection in
  its source.
- **crc32fast / crc32c** — see the text-parsing reference (both runtime-dispatched;
  crc32fast's 7314 MB/s is an old README figure from crc32fast 1.0.0).
- **rapidhash is NOT SIMD** — explicitly "no dependency on vectorized or
  cryptographic hardware instructions".

## Crypto (RustCrypto — the highest-confidence tier in the research)

All production-grade:

- **aes 0.9.4** (393M DL, 2026-11-02; MSRV 1.89): backends AES-NI, aarch64 AESE, fixslice,
  and **runtime VAES-256/512** (`src/backends/x86_vaes256.rs`/`x86_vaes512.rs`, cpufeatures
  tokens for vaes and avx512f+vaes) — a stock x86 binary scales from AES-NI to AVX-512 VAES
  with zero build flags. On aarch64, detection is runtime on Linux and macOS only; other
  platforms need the `aes` target feature.
- **chacha20 0.10.2** (343M DL): hand-written soft/sse2/avx2/avx512/neon backends;
  **ppv-lite86 is gone** from the dep list; SSE2/AVX2 runtime-detected. AVX-512 is opt-in:
  `--cfg chacha20_avx512` adds it to runtime autodetection; forcing it needs that plus
  `--cfg chacha20_backend="avx512"` and avx512f/vl compiled in, else `compile_error!`.
- **poly1305 0.9.1** (126M): runtime AVX2 via a `union` + ManuallyDrop dispatch.

`age` depends on these (aes, chacha20poly1305). **rustls does not by default**: rustls
0.23.46's default provider is `aws_lc_rs`, with `ring` optional. Don't cite rustls as
evidence for these crates.

## TLS provider tier (rustls, aws-lc-rs, ring)

- **rustls defaults to the aws-lc-rs provider** for the whole 0.23.x line
  (`default = ["aws_lc_rs", …]` in rustls/Cargo.toml at tag v/0.23.0), with ring as a
  feature-flag fallback. Project benchmarks (2026-03-07, Xeon E-2386G, vendor-reported) put
  rustls 0.23.37 + aws-lc-rs 1.16.0 first in 14 of 16 tests vs OpenSSL 3.6.1 and BoringSSL,
  with BoringSSL taking the two send-throughput rows. Cipher kernels alone do not decide
  this: in the 2024-10-31 ARM64 report (Ampere Altra Q80-30), the three libraries'
  AES-256-GCM crypto-tool microbenchmarks sat within 0.2% (BoringSSL 2268 / aws-lc 2267 /
  OpenSSL 2264 MB/s; the report says "little variance between them") while rustls still
  "trails a little in throughput tests" end-to-end. The rustls 0.22 evaluation
  (memorysafety.org, 2024-01-04) put an API-forced extra receive copy at 7–17% of receive
  throughput and allocator choice (jemalloc vs glibc malloc) at >2× send throughput.
  https://rustls.dev/perf/ ,
  https://rustls.dev/perf/2026-03-07-report/ ,
  https://rustls.dev/perf/2024-10-31-arm64/ ,
  https://www.memorysafety.org/blog/rustls-performance/
- **SIMD-specific lesson**: rustls 0.22.0 on aws-lc-rs had ~45% lower ChaCha20 throughput than
  OpenSSL 3.2.0 because OpenSSL used AVX-512 (equalized when OpenSSL's AVX-512 was disabled;
  memorysafety.org, 2024-01-04). On AES-GCM throughput and RSA server handshakes, rustls.dev's
  2024-10-18 x86 report credits AVX-512F/VAES and AVX-512IFMA, contributed by Intel, for the
  advantage of rustls/aws-lc and OpenSSL. Which vector width the *backend* engages is a
  competitive differentiator in bulk ciphers, so check the provider's kernel list, not just
  the algorithm name. (rustls.dev publishes AES-GCM-only throughput tables; current ChaCha
  numbers need local measurement.) https://rustls.dev/perf/2024-10-18-report/
- **Primitive split and the benchmark-equivalence trap** (rscrypto's P-256 ECDH development
  snapshot, retained Granite Rapids run, Criterion, 5% tie band; published by a competing
  library): aws-lc's agreement beat ring's (37.255 µs vs 45.600 µs) while ring's public-key
  derivation beat aws-lc's equivalent import-plus-public row (10.712 vs 16.109 µs), so pick by
  operation and target hardware. APIs with different precomputation boundaries (aws-lc
  "cached-public" ~1.3–1.7 µs vs import-plus-public ~16 µs) produce ~10× phantom wins unless
  the comparison contract is stated: always pin what setup work is inside the timed region
  when benchmarking dispatch layers.
  https://github.com/loadingalias/rscrypto/blob/main/benchmark_results/OVERVIEW.md
- **sha2 backend matrix** (sha2 0.11 README; extends the feature-flag check pattern): SHA-256
  fast paths are `x86-sha` (SHA-NI) and `aarch64-sha2`; **SHA-512's x86 fast path is AVX2**
  (`x86-avx2`) plus `aarch64-sha3`; also `loongarch64-asm`, `riscv-zknh` (experimental,
  nightly), `wasm32-simd128`. Runtime detection is the default on aarch64/x86 with a soft
  fallback; force via `--cfg sha2_256_backend=…`/`sha2_512_backend=…`, or `sha2_backend`
  (`soft` or `riscv-zknh` only), which overrides both. Soft/zknh backends unroll round loops
  by default; `sha2_backend_soft = "compact"` or `sha2_backend_riscv_zknh = "compact"` opts
  out for smaller binaries. **sha2 0.10.x differs**: its aarch64 backend needs the `asm`
  feature. https://raw.githubusercontent.com/RustCrypto/hashes/master/sha2/README.md

## Compression

- **flate2 + zlib-rs**: the one-line feature swap, which needs `runtime_detection` for x86
  SIMD to engage; full detail in the text-parsing reference (flate2's default backend is
  miniz_oxide — zlib-rs is strictly opt-in).
- **lz4_flex 0.14.0** (167M): pure Rust. **Default features are safe (`safe-encode`/
  `safe-decode`), and those are not the numbers that beat C.** README, 66 KB JSON, rustc 1.69,
  Ryzen 7 5900HX (vendor), compress/decompress MiB/s: safe 1272/4540, C lz4 via lzzz
  1469/5313, unsafe 1615/5512, unsafe with `unchecked_decode` 1615/5973. Disable default
  features for the unsafe path. C lz4's `lz4.c` itself contains no SIMD intrinsics
  (grepped from lz4-sys 1.11.0), so this shows pure Rust can tie a scalar C codec, not C
  SIMD.
- **zstd 0.14.3** (462M): C bindings; threading is C's own (`zstdmt` feature,
  `Encoder::multithread(n)`), **not rayon**; `no_asm` feature exists. zstd's SIMD
  lives in the C library with C-side dispatch.

## Data-frame engines

- **polars 0.55.2**: its `simd` feature chains to **nightly `std::simd`**
  (polars-arrow bitmask.rs uses `std::simd::Mask`; repo pins nightly-2026-09-01; the
  `nightly` feature implies `simd`) — polars' explicit SIMD is opt-in and
  nightly-only. Default stable builds rely on autovectorization plus external SIMD
  deps (atoi_simd, simd-json, simdutf8).
- **arrow-rs 60.1.0** is the philosophical contrast: in arrow-buffer, arch usage is limited
  to `util/bit_util.rs` (BMI2 `pext`/`pdep` behind compile-time cfg) and `bigint/div.rs`.
  The original research found the same two files repo-wide; other workspace crates were not
  re-checked for 60.1.0. Trust autovec + bit ops.
- **arrow2 is archived** (since 2024-02-27; last release 0.18.0, 2023-09) — do not
  recommend; polars-arrow is the descendant.

## ML inference

- **rten** is the go-to pure-Rust ONNX CPU runtime; **rten-simd** (see the
  explicit-vector table) is its stable multiversioning framework — also the
  recommended standalone choice for stable-Rust CPU kernels.
- **candle** delegates CPU matmuls to the `gemm` crate (0.19.0, wasm-simd128
  enabled) — candle's CPU SIMD story *is* the pulp/gemm ecosystem.

## Media codecs

- **zune-jpeg 0.5.15** (153M): "`unsafe` is only used for SIMD intrinsics, and can be
  turned off entirely both at compile time and at runtime"; main adoption path is
  the `image` crate's `jpeg` feature (zune-core + zune-jpeg + jpeg-encoder — and
  jpeg-encoder is built with `features=["simd"]`, so the encode side is SIMD too);
  intrinsics perform poorly in debug builds — set `opt-level=3` for the package in
  dev profiles.
- **jxl-oxide 0.12.6** (tirr-c; 2026-05-29; 2.93M DL): the best non-zune image-codec SIMD
  exemplar — runtime-dispatched `#[target_feature(enable="avx2")]`+`[fma]` / NEON kernels in
  jxl-color 0.11.0 (`tf.rs`, `xyb.rs`) and jxl-modular 0.11.3 (`transform/rct.rs` picks via
  `is_x86_feature_detected!`/`is_aarch64_feature_detected!`).
- **rav1e 0.8.1**: speed from hand-written **NASM assembly** — x86_64 requires
  **NASM 2.14.02+** (enabled by default); `threading` is **default-on** via
  maybe-rayon (serial fallback shim); `RAV1E_CPU_TARGET=rust` disables asm. Its x86
  SIMD is NASM, not Rust intrinsics.
- **Audio decode**: **symphonia 0.6.1** (2026-08-13, active, used by rodio) —
  its default features include `opt-simd`, which forwards to symphonia-core's
  opt-simd-sse/avx/neon, implemented as **rustfft's** SIMD features (rodio surfaces
  it as `simd = ["symphonia/opt-simd"]`). Symphonia's *own* source contains zero
  core::arch/target_feature (repo-wide grep in the original research) — its SIMD is
  rustfft's, on by default. **lewton** (Vorbis) is unmaintained (last release 2021),
  `#![forbid(unsafe_code)]`, no SIMD — symphonia is the right replacement.

## Vector search / quantized ANN

- **turbovec 1.1.2** (RyanCodrai/turbovec, **17,460★**, 2026-10-06; 88.7K DL) — Rust
  vector index on TurboQuant (arXiv 2504.19874) with **hand-written kernels** (NEON on ARM,
  AVX-512 and AVX2 on x86, scalar fallbacks), runtime dispatch via
  `is_x86_feature_detected!` in `src/{encode,pack,rotation,search}.rs`; README claims 4.4×
  FAISS FastScan at 4-bit and 2.2× at 2-bit (vendor). Young and effectively
  single-maintainer (364 commits; the next human contributors have 1 each) — normal caution —
  but the SIMD engineering is real and inspectable.
- **quickwit-oss/bitpacking** 0.9.3 (Lemire simdcomp port; README claims over 4 billion
  integers per second, vendor; the tantivy/quickwit primitive).
- Also: `hora` (crate name; `hora-search` is the GitHub org, not a crate) has 2.7K★ but **no
  crates.io release since 0.1.1 in 2021-08** — treat as stale. sassy 0.3.0 (SIMD approximate
  string matching, active research code), varint-simd (dormant since 2024-09 — do not
  recommend).

## Apple Accelerate (the macOS math route)

- **apple-accelerate 0.4.2** (repo doom-fish/accelerate-rs, 2026-10-26) — the broadest
  binding found, but nearly unadopted (228 DL, 3★): vDSP radix-2 FFT, biquad, vector math,
  Hamming/Blackman; BLAS sdot/sgemv/sgemm; LAPACK LU/solves; BNNS ReLU/sigmoid
  (+BnnsGraphCompileOptions, macOS 15+); Sparse; vImage `ImageBuffer` (rotate/
  box-convolve/scale/alpha-blend); `raw-ffi` feature exposes ~1,580 bindgen
  functions.
- The drop-in BLAS/LAPACK path is **blas-src 0.14.0 / lapack-src 0.13.0
  `accelerate` features** (accelerate-src just links the framework; 1.29M DL).
- The common *indirect* route is whisper.cpp's `-DGGML_ACCELERATE` on macOS via
  whisper-rs. (objc2-accelerate does not exist — Accelerate is pure C.)
- Context from the research: Accelerate's BLAS routes to Apple's AMX matrix
  coprocessor, which is reachable but undocumented by Apple (vDSP/BNNS routing
  inferred from reverse-engineering, not Apple-documented). The third-party crates
  are `amx-sys`/`amx-rs` 0.0.3 (benchmarked at ~92% of Accelerate sgemm on an M4 Pro
  VM — vendor; 188 and 79 DL). AMX/SME kernel authoring is rust-simd-kernels territory.

## Rayon-pairing summary (verified against every Cargo.toml in the research)

Know which crates bring their own threading before adding rayon around them:

- **Built-in rayon**: blake3 (`rayon` feature, rayon-core), rav1e (maybe-rayon
  behind **default-on** `threading`), faer (**default-on** rayon).
- **C-internal threads**: zstd (zstdmt), MKL/TBB (iomp/seq).
- **No threading, caller parallelizes**: rustfft/realfft, xxhash-rust, highway
  (features are only `[std]`), lz4_flex, zune-*, glam, wide/pulp (zero rayon
  references in any of them).

Standard composition: `rayon::par_iter()` over independent items with each item's
inner loop SIMD-accelerated. Threading/pool mechanics belong to
**rust-parallel-cache**.

## C-bindings pattern (when there is no Rust crate)

`-sys` crate vendors C source, compiles with `cc`, safe wrapper on top; SIMD stays
in C with C-side dispatch (zstd is the exemplar; `ada-url` does the same for C++). lz4_flex
shows careful pure Rust can match a scalar C codec, which keeps the bar high for byte-oriented
formats. **intel-mkl-src** (0.8.1, 2022, stale) and **ispc 2.0.4** (unsafe FFI,
external ISPC compiler + libclang required; ~160 downloads/month crate-wide) are
niche — the ecosystem chose in-language portable SIMD.

## Fleet deployment evidence — the 2026 browser-scale tier

Adoption evidence stronger than download counts: Rust SIMD crates decoding for browser fleets.
All numbers vendor-/author-reported except where marked; sources inline.

- **image-png is Chromium's default PNG decoder since M139 (August 2025), all platforms,
  desktop and mobile** — "the switch to image-png for billions of users" (image-rs). Its
  checksum path rides **simd_adler32 and crc32fast**, which the post says "now utilize AVX-512
  and NEON intrinsics" (simd-adler32 0.3.10 still gates its AVX-512 path behind the
  nightly-only `nightly` feature); the decoder is deliberately **SSE2-baseline** ("confined to
  the baseline SSE2 instruction set"). Two upgrade paths — keep them separate: SSE4.2 is
  **measured headroom, not implemented** ("SSE4.2 would be beneficial at least to Paeth
  unfiltering"), while the crate's `unstable` feature, nightly only, gates the separate
  **std::simd codepaths contributed by Chromium**, which are not enabled by default and not in
  the post's benchmarks; they improve x86 but are "a mixed bag on ARM" (better on efficiency
  cores, worse on high-performance cores). Flipping `unstable` buys the std::simd paths, not
  SSE4.2 Paeth gains. Their benchmark discipline is the copyable part: all 2,848 images of the
  independent third-party QOI corpus, with the C implementations built against zlib-ng "to give
  them the best possible chance". The non-SIMD multipliers mattered as much as the SIMD:
  smaller internal buffers keep data in faster cache tiers between decompression and
  unfiltering.
  Source: https://blog.image-rs.org/2026/06/18/png-adoption.html
- **zune-jpeg has been the `image` crate's JPEG decoder since 0.25.0** (153M downloads; latest
  stable 0.5.15, with 0.5.16-rc3 released 2026-10-19 — crates.io API, 2026-11-05). Vendor claim:
  it tries to match libjpeg-turbo, with speeds within ±10 ms, while staying "as safe as
  possible"; the README lists "Single-threaded decoding" among its features.
  Sources: https://github.com/image-rs/image/blob/main/CHANGES.md ;
  https://github.com/etemesi254/zune-image/tree/dev/crates/zune-jpeg
- **jxl-rs (libjxl org) is the JPEG XL decoder in both Google Chrome/Chromium and Mozilla
  Firefox** per its README. In Firefox it has been a Labs checkbox since 152 (June 2026), and
  Mozilla's intent-to-ship moved default-on to the 158 train; when that thread opened, Chrome
  had it behind a flag. Performance "closely matches (and sometimes exceeds) the C++ reference".
  Mozilla's precondition for shipping was a memory-safe decoder replacing a reference decoder
  of "more than 100,000 lines of multithreaded C++". One participant in the intent-to-ship
  thread measured lossless decode at 15–20× slower than lossless WebP, and libjxl's `djxl` at
  about 20× in the same test: a single user's numbers, not vendor-reported, but they point to
  format cost rather than a Rust regression. Its unsafe-SIMD governance rule is worth adopting
  for any hand-kernel crate: it requires unsafe code "to have extensive safety comments and to
  be reviewed by a non-author Unsafe Rust expert".
  Sources: https://github.com/libjxl/jxl-rs ;
  https://github.com/mozilla/standards-positions/pull/1064 ;
  https://groups.google.com/a/mozilla.org/g/dev-platform/c/3YMV4MS34KA ;
  Firefox Labs detail: https://tonisagrista.com/blog/2026/firefox-jpegxl/

### Check the hardware path before assuming the crypto crate is slow

Polar Signals' S2 case study (customer-reported in a vendor-published post): profiling showed
**SHA256 checksum computation at 68.37% of CPU** when writing to S3 Express; a one-line change
enabling sha2's hardware acceleration on Graviton cut it to 31.82% and let S2 push ≥2× throughput
at the same compute spend. The post does not name the sha2 version or the exact change, and the
defaults differ: sha2 0.10.x reaches aarch64 hardware through its `asm` feature, while 0.11
detects it at runtime by default. The pattern generalizes: before declaring a crypto crate
"slow", profile it and confirm the hardware path is actually compiled in and detected for your
target and crate version.
Source: https://www.polarsignals.com/blog/posts/2025/02/11/doubling-throughput-with-continuous-profiling-and-optimization
