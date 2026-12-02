# SIMD Crates — Numeric, Hashing, Crypto, Compression, ML, Media

Golden rule: runtime-dispatched stable crates first; compile-time crates (`xxhash-rust`, `glam`, `wide`, `ahash` AES) require build-flag control.

## Explicit-vector crates as dependency picks
| Crate | Dispatch | Pick guidance |
|---|---|---|
| `wide` | **build-time only** (no `multiversion`) | Drop-in `std::simd`-like API; MSRV 1.89; lowest friction when you control build flags |
| `pulp` | **runtime** (`Arch::new().dispatch`) | Powers `faer`; native-width only, sparsely documented, production-proven |
| `fearless_simd` | one-time `Level` + `#[simd]` | All-in-one Linebender crate (`vello`, `blitz`); MSRV 1.89; no trig; benchmark alongside `pulp` |
| `rten-simd` | **runtime** (`SimdOp` trait) | Stable manual multiversioning (MSRV 1.94); re-checks macOS AVX-512 via `sysctlbyname` |
| `safe_arch` | compile-time `#[cfg]` only | Substrate for `wide`, wrong pick for application code |
| `vek` / `simdeez` | none on stable / **avoid** | `vek` is scalar on stable; `simdeez` has open ULP bugs (`#131`) |

## Math, linear algebra, & Apple Accelerate
- **`glam`**: 128-bit SIMD (`Vec3A`/`Vec4`/`Mat4`), **compile-time only** (`core-simd` = nightly; `fast-math` removed in 0.34).
- **`faer`**: `pulp::WithSimd` dispatch + `private-gemm-x86`; `rayon` is **default-on**.
- **`matrixmultiply`**: transparent runtime SIMD GEMM already used by `ndarray`, `nalgebra` (`std`), and `burn-ndarray`.
- **`rustfft` / `realfft`**: runtime cascade (AVX+FMA → SSE → NEON → WASM → scalar). **Bypassing `FftPlanner` disables all SIMD.** No AVX-512, no internal threading. `phastft` uses `fearless_simd` (unsafe-free, power-of-two). `rubato` uses `rustfft`/AVX/NEON for audio resampling.
- **Apple Accelerate**: `blas-src` / `lapack-src` with `accelerate` feature for drop-in BLAS/LAPACK (AMX-backed). `apple-accelerate` wraps vDSP/BNNS/vImage; `amx-sys`/`amx-rs` target raw AMX.

## Hashing, checksums, crypto, & TLS
- **`blake3`**: runtime x86 (`cpufeatures`), compile-time NEON/WASM; `rayon` feature (`update_rayon`). Default x86 uses C/asm via `cc` (`prefer_intrinsics`/`pure` stay C-free). Not a password KDF.
- **`blake2b_simd` / `blake2s_simd`**: 100% stable, runtime detection.
- **`xxhash-rust`** (xxh3): **compile-time only**, BSL-1.0 license. **`highway`**: keyed, runtime (SSE4.1/AVX2/NEON), poor <100 B. **`ahash`**: AES path is compile-time only (`target_feature = "aes"`).
- **`crc-fast`**: runtime PCLMULQDQ/VPCLMULQDQ/PMULL for generic CRC-16/32/64; `simd-adler32` is already inside `png`/`fdeflate`/`miniz_oxide` (`simd` feature).
- **RustCrypto (`aes`, `chacha20`, `poly1305`, `sha2`)**:
  - `aes`: runtime-scales AES-NI → VAES-256/512; runtime aarch64 on Linux/macOS.
  - `chacha20`: runtime SSE2/AVX2; AVX-512 opt-in via `--cfg chacha20_avx512`.
  - `sha2` 0.11: runtime-detects SHA-NI, AVX2 (SHA-512), aarch64 SHA2/SHA3; override via `--cfg sha2_256_backend=…` / `sha2_512_backend=…` (`sha2` 0.10.x needed `asm` feature on aarch64). Profile before blaming crypto crates: missed hw acceleration often dominates CPU.
- **TLS (`rustls`)**: defaults to `aws_lc_rs` (`ring` optional). Check provider vector width (AVX-512 VAES/IFMA), buffer copies, and allocator (`jemalloc`), not just cipher microbenchmarks.

## Compression, data frames, ML, media, & vector search
- **Compression**: `flate2` + `["zlib-rs", "runtime_detection"]` (default is `miniz_oxide`); `lz4_flex` (safe default; disable default features for unsafe path matching scalar C `lz4`); `zstd` (C SIMD + `zstdmt` threading).
- **Data frames**: `polars` `simd` feature needs **nightly** (`std::simd`); stable builds rely on autovec + `atoi_simd`/`simd-json`/`simdutf8`. `arrow-rs` uses autovec + BMI2 bit ops; `arrow2` is archived.
- **ML**: `rten` (`rten-simd`, int8 SDOT/VNNI); `candle` (`gemm` crate); `burn-flex` (`gemm` + `macerator`); `half` (`f16`/`bf16` conversion, needs `std` for runtime detection).
- **Media**: `zune-jpeg` (via `image`, set `opt-level = 3` in dev); `jxl-oxide` / `jxl-rs` (runtime AVX2+FMA/NEON); `fast_image_resize`; `rav1e` (requires NASM >= 2.14.02, `threading` default-on); `symphonia` (`opt-simd` via `rustfft`); `vello_cpu` (`fearless_simd` + optional `rayon`).
- **Vector / array**: `argminmax` (branchless 1-pass), `turbovec` (NEON/AVX2/AVX-512, young), `bitpacking` (quickwit), `oxiblas-core`, `reed-solomon-simd`, `gearhash`, `numkong` (C via `cc`, AMX/SME).

## Browser-scale fleet evidence & governance
- `image-png` (Chromium default PNG decoder) pairs `simd-adler32` + `crc32fast` with SSE2-baseline decode and small cache-friendly buffers.
- `zune-jpeg` is `image`'s default JPEG decoder (`opt-level = 3` in dev profiles); `jxl-rs` is Chrome/Firefox's JPEG XL decoder (requires `unsafe` safety comments + non-author expert review).
- Always profile before blaming a crypto crate: missing hardware feature flags (`sha2` 0.10 `asm` on aarch64, or `runtime_detection` on `flate2`) often explain >50% CPU hotspots.

## C-bindings pattern & discovery note
- When no pure-Rust crate exists, `-sys` crates vendor C/C++ via `cc` with C-side SIMD dispatch (`zstd`, `ada-url`). `intel-mkl-src` (stale) and `ispc` (external toolchain) are niche.
- `awesome-rust` and `awesome-simd` omit `fearless_simd`, `wide`, `pulp`, `rten-simd`, `argminmax`, and `matrixmultiply` — search GitHub `topic:simd language:rust` instead.

## Rayon-pairing summary
| Threading model | Crates | Guidance |
|---|---|---|
| Built-in `rayon` | `blake3` (`rayon`), `rav1e` (`threading` default), `faer` (default) | Avoid double-parallelizing outer loops |
| C-internal threads | `zstd` (`zstdmt` / `Encoder::multithread`) | Configure worker count on C encoder |
| No internal threads | `rustfft`, `xxhash-rust`, `highway`, `lz4_flex`, `zune-*`, `glam`, `wide`, `pulp` | Parallelize items with `rayon::par_iter()` |

Standard composition: `rayon::par_iter()` over independent items with each item's inner loop SIMD-accelerated. Threading/pool mechanics belong to `rust-parallel-cache`.
