# `serde_json` → `simd-json` / `sonic-rs` Migration

Benchmark `serde_json` vs `simd-json` vs `sonic-rs` on your **actual payload shapes** in release mode before migrating.

## Decision matrix
| Constraint | Pick | Why |
|---|---|---|
| One binary runs everywhere; API changes OK | **`simd-json`** | Runtime-dispatched on x86 (AVX2+PCLMULQDQ → SSE4.2 → fallback) & NEON; no build flags |
| Must keep `serde_json`-like API or control all builds | **`sonic-rs`** | Near drop-in (`serde` derive, `json!`); **compile-time SIMD only** |
| Partial field access on huge docs (no DOM) | **`sonic-rs` `lazyvalue`** | `to_lazyvalue` / `get_from_str` / `get_many` pointer-style access |
| Only string escaping is hot | **`json-escape-simd`** | Extracted from `sonic-rs` escaping kernels |
| Non-x86_64 / non-aarch64 or float-heavy typed | `serde_json` / std | `std` `FromStr` already uses fast-float; `sonic-rs` warns non-x86/arm is slow |

## `simd-json` migration details
1. **Mutable input**: every parser takes `&mut [u8]` (in-place unescaping). Reuse a `Vec<u8>` buffer or copy per request (`from_str` is `unsafe` and takes `&mut str`).
2. **Own DOM types**: uses `BorrowedValue` / `OwnedValue` / `Tape` instead of `serde_json::Value`. Typed `serde` derive (`serde_impl` default feature) is the least invasive path.
3. **Import `simd_json::prelude::*`** for trait methods; enable `ordered-float` if `Eq` on `f64` keys is needed.
4. **Hot-loop buffer reuse**: hold `simd_json::Buffers` and reuse across parses:
```rust
use simd_json::Buffers;
let mut buffers = Buffers::default();
let val: MyStruct = simd_json::serde::from_slice_with_buffers(&mut bytes, &mut buffers)?;
// Or tape reuse: simd_json::to_tape_with_buffers(&mut bytes, &mut buffers)?;
```
5. **Allocator & features**: allocator-sensitive (`mimalloc`/`jemalloc`/`snmalloc` often help — measure); evaluate `known-key`, `big-int-as-float`, `approx-number-parsing` only with parity tests.
6. **Verify kernel**: call `Deserializer::algorithm()` at runtime to confirm NEON / AVX2 / SSE4.2 / fallback.

## `sonic-rs` migration details
1. **Compile-time SIMD trap**: `src/util/arch/mod.rs` checks `cfg` at compile time (`avx2` + `pclmulqdq` + `sse2` on x86_64; NEON baseline on aarch64).
   - Default `x86_64-unknown-linux-gnu` **silently compiles the scalar fallback** with zero warnings.
   - **`-C target-cpu=x86-64-v3` is NOT enough** (lacks `pclmulqdq`). Configure `.cargo/config.toml`:
     ```toml
     [target.x86_64-unknown-linux-gnu]
     rustflags = ["-C", "target-cpu=x86-64-v3", "-C", "target-feature=+pclmulqdq"]
     ```
   - Verify with `rustc --print cfg` that `avx2`, `pclmulqdq`, and `sse2` are all active.
2. **Opt-in 512-bit**: enable `avx512` feature if targeting AVX-512.
3. **`*_unchecked` APIs**: skip UTF-8 validation — only use on trusted/pre-validated input.

## Migration checklist
1. Capture a representative payload corpus (sizes, nesting, escapes, number density).
2. Run a `criterion` A/B in `--release` (`rust-superopt` hygiene).
3. Apply API/buffer changes (`simd-json`) or `.cargo/config.toml` target flags (`sonic-rs`).
4. **Parity-test against `serde_json`** (keep as `[dev-dependencies]` oracle):
   - empty and tiny documents
   - adversarial escapes (`\"`, `\\`, `\uXXXX` surrogates)
   - deeply nested arrays/objects
   - numbers at the `f64` precision boundary
   - invalid UTF-8 (especially if touching `*_unchecked`)

## Footnote: `jiter`
`jiter` ships baseline compile-time SSE2/NEON in `src/simd/` (no runtime dispatch, no AVX2). Fast and width-capped; for AVX2 JSON throughput, choose `simd-json` or `sonic-rs`.

## Quick verification commands
```sh
# Confirm sonic-rs target features are active on x86_64:
rustc --print cfg --target x86_64-unknown-linux-gnu -C target-cpu=x86-64-v3 -C target-feature=+pclmulqdq | grep -E "avx2|pclmulqdq|sse2"
```
For `simd-json`, log `simd_json::Deserializer::algorithm()` in a startup smoke test to confirm NEON / AVX2 / SSE4.2 rather than the scalar fallback.
