# Release Flags per Platform

Put CPU-specific flags in the matching target table in `.cargo/config.toml`. Cargo's precedence is `CARGO_ENCODED_RUSTFLAGS`, then `RUSTFLAGS`, then the combined matching target triple and `cfg` entries, then `build.rustflags`. Check `cargo -vv` if a wrapper may supply environment flags and bypass the target table.

## Release profile (all platforms)
```toml
[profile.release]
opt-level = 3          # Start here for throughput and compare level 2
lto = "thin"           # "fat" builds slower; measure if it pays
codegen-units = 1      # more inlining/vectorization across CGUs, slower builds
# panic = "abort"      # only when nothing uses catch_unwind
```
- `[profile.bench]` inherits `[profile.release]`. Cargo already strips debuginfo when `debug = false`; set `debug = true` for profiler symbols. Cargo ignores `panic` for tests/benches.
- `"s"` and `"z"` prioritize size. `"z"` disables loop autovectorization. Vector instructions from intrinsics, copies, or other code generation can still appear, and inlining remains possible. Compare size and throughput on the target before choosing a level or applying it per package (`[profile.release.package.<name>]`).
- `RUSTFLAGS` / config flags recompile dependencies; `std` stays at target baseline unless rebuilt with nightly `-Zbuild-std`.

## x86_64 baselines
Target defaults (`rustc --print cfg --target <triple>`): `x86_64-unknown-linux-gnu` = **SSE2 only**; `x86_64-pc-windows-msvc` adds SSE3 + CMPXCHG16B; `x86_64-apple-darwin` = up to SSE4.1.
1. **Default + runtime dispatch** (`is_x86_feature_detected!`): default for portable binaries.
2. **`-C target-cpu=x86-64-v2`** (SSE4.2 + POPCNT + CMPXCHG16B): reasonable if floor is Windows 11 24H2+.
3. **`-C target-cpu=x86-64-v3`** (AVX2 + FMA + BMI1/2 + LZCNT + MOVBE; **no `pclmulqdq`**): safe for RHEL 10+ fleets or opt-in `amd64v3` builds. Verify hypervisor exposes AVX2 in VMs.
4. **`x86-64-v4`** (AVX-512 F/CD/BW/DQ/VL): use runtime dispatch instead of raising whole-binary floor.
Verify Linux host support: `/lib64/ld-linux-x86-64.so.2 --help | grep supported`.

## macOS (aarch64-apple-darwin)
Default target **already enables `neon`, `dotprod`, `fp16`, `aes`, `crc`, `rdm`, `sha2`, `sha3`** (plain `cargo build --release` emits `udot.4s` with zero flags).
- **`i8mm`** is absent by default (M2+ only; use runtime detection). `sve` is absent even on `apple-m4`.
- `-C target-cpu=native` on M3 Max adds only `bf16`, `bti`, `i8mm`. Always verify with `rustc --print cfg`.

## WebAssembly SIMD pipeline
`wasm32` has **no SIMD by default** and **no runtime detection**: unsupported features fail at module **load-time validation**.
- **`+simd128`**: safe across current browsers and Node (Chrome 91, Firefox 89, Safari 16.4, Node 16.4; test target WebViews).
- **`+relaxed-simd`**: Chrome 114, Firefox 145, Node 21.0, **Safari flag-only** — requires **dual builds + JS detection** (`wasm-feature-detect` / `WebAssembly.validate`).
- **`memory64`**: 10–100%+ slower than 32-bit wasm due to bounds checks; use only if >4 GB RAM is required.
- **`wide-arithmetic`**: Phase 4, flag-only in browsers (standalone runtimes Wasmer/Wasmi ship it).

Build pipeline (keep `opt-level = 3` in Rust; do size work in `wasm-opt`):
```sh
RUSTFLAGS="-C target-feature=+simd128" cargo build --release --target wasm32-unknown-unknown
wasm-bindgen --target web target/wasm32-unknown-unknown/release/mycrate.wasm --out-dir pkg
wasm-opt -O3 -o pkg/mycrate_bg.wasm pkg/mycrate_bg.wasm
```
- `wasm-opt` reads rustc's `target_features` section automatically; if stripped, pass `--all-features` (because bulk-memory ops are emitted by default).
- `wasm-pack build --release` wraps this chain (custom flags in `[package.metadata.wasm-pack.profile.release]`).
- Portable MVP floor for constrained engines: `--target wasm32v1-none`.

## Decision table
| Target fleet | Flags | Dispatch strategy |
|---|---|---|
| Linux mixed/unknown | default | `is_x86_feature_detected!` |
| Linux RHEL 10+ only | `-C target-cpu=x86-64-v3` | optional (AVX2 baseline) |
| Windows 11 24H2+ only | `x86-64-v2` | runtime dispatch still safer |
| macOS aarch64 | default | optional `+i8mm` detection |
| General web | `+simd128` | none (load-time validation) |
| Web max-perf | dual build (`+simd128` / `+relaxed-simd`) | JS `WebAssembly.validate` |
| Embedded / MVP wasm | `wasm32v1-none` | none |
