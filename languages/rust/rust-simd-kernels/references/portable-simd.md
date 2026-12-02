# Portable SIMD Layers — Pick and Use (Rung 2)

## Stable crates
| Crate | Dispatch | Key facts |
|---|---|---|
| `wide` | **build-time only** | Drop-in `std::simd`-like API; incompatible with `multiversion`; x86 defaults SSE2; `sin_cos` has unspecified precision |
| `pulp` | **runtime** (`Arch::new().dispatch`) | Powers `faer`; native-width only; sparsely documented; put intrinsics inside `isa.vectorize(#[inline(always)] \|\| ...)` (`simd_type!` for non-level intrinsics) |
| `fearless_simd` | `Level` token + `#[simd]` | Linebender (`vello`, `blitz`); caches `Level` in `LazyLock` (Ice Lake AVX-512 / v3 / v2 / SSE2 / NEON / WASM); `kernel!` safe macro; no trig; `simd: S` boilerplate |
| `rten-simd` | **runtime** (`SimdOp` trait) | Stable manual multiversioning (`#[target_feature]` inner fns); re-checks macOS AVX-512 via `sysctlbyname`; MSRV 1.94 |
| `archmage` | CPU-tier token + `incant!` | `#![forbid(unsafe_code)]` via `summon()` proof tokens; audit kernels (`magetypes` sibling excluded in survey) |
| `macerator` | **runtime** | Element-type generics + f16 (used by `burn`); drops safe intrinsic access; MSRV 1.94 |
| `vek` / `simdeez` | none on stable / **avoid** | `vek` is scalar on stable; `simdeez` has open ULP bugs (`#131`) |

*(Note: Shnatsel's 2026 SIMD survey discloses he maintains `fearless_simd`; benchmark `fearless_simd` vs `pulp` on your own kernels.)*

## `multiversion` crate (0.9+)
```rust
#[multiversion::multiversion(targets("x86_64+avx+avx2"))]
fn kernel(a: &[f32], b: &[f32]) -> Vec<f32> { /* ... */ }

#[multiversion::multiversion(targets = "simd")]
fn kernel2(a: &[f32]) -> f32 { /* ... */ }
```
- Features are detected once and cached in a static atomic; each call pays ~a dozen instructions of dispatch overhead. Put `#[multiversion]` on loop-level functions, `#[inline(always)]` on small leaf helpers. No `self`/`Self`/`impl Trait` returns.
- Pairs well with autovectorization and nightly `core::simd`. AVX-512 requires Ice Lake extensions unless `--cfg multiversion_allow_slow_avx512` is set.
- `cargo-multivers` (whole-binary) only pays off for long-running programs due to startup cost.

## Hand-rolled `memchr` `Vector`-trait pattern
```rust
trait Vector: Copy {
    unsafe fn splat(byte: u8) -> Self;
    unsafe fn cmp_eq(self, other: Self) -> Self;
    unsafe fn movemask(self) -> u64;
}
#[inline(always)]
fn memchr_generic<V: Vector>(h: &[u8], b: u8) -> Option<usize> { /* ... */ }

#[target_feature(enable = "avx2")]
unsafe fn memchr_avx2(h: &[u8], b: u8) -> Option<usize> { memchr_generic::<__m256i>(h, b) }
```
- **Caveats**: requires `#[inline(always)]` on the entire call stack (a missing annotation silently kills inlining and tanks speed), `unsafe` everywhere, and a per-arch `movemask` strategy (NEON has no `pmovmskb`).
- AVX2 vs AVX-512 kernels often need structurally different algorithms, not just wider lanes.

## `core::simd` / `portable_simd` (nightly-only, `#86656`)
- Blocked on API redesign (`#493` separating scalar type from length, `#483` mask generics); no stabilization ETA. `SimdFloat` lives at `std::simd::num::SimdFloat` (trait is `pub impl(self)`).
- Supports x86, aarch64, armv7-NEON, wasm32, powerpc, loongarch64 — **not RISC-V** (scalar fallback).
- **`swizzle_dyn` trap**: fast path is chosen when `std` is compiled (needs `-Zbuild-std` + `target-cpu` flags; runtime multiversioning cannot fix it).
- **`sin()` is scalar libm per lane** (`sleef` doesn't compose with `multiversion`); `reduce_sum()` emits scalar `fadd` tails.
- `packed_simd_2` is frozen nightly-only (`packed_simd2` does not exist on crates.io).

## Cross-language design precedents
- **Two levels**: every mature ecosystem splits arch intrinsics from a shape-portable layer (Go `archsimd`/`simd`, .NET `Vector128/256/512`/`TensorPrimitives`, Java `Vector<E>`).
- **Shape portability**: native-width (`pulp`) is fastest but machine-dependent; fixed-width (`Simd<T, N>`) is portable across targets.
- **Tail ownership**: layer APIs should own ragged remainders internally instead of pushing tail loops onto callers.

## Choosing in one paragraph
Runtime-dispatched single binary with low ceremony → `fearless_simd` or `pulp` (benchmark both). Full control of build flags → `wide`. Plain stable multiversioning without a DSL → `rten-simd` or `multiversion`. `#![forbid(unsafe_code)]` → `archmage` (audit kernels). Element-type generics → `macerator`. Nightly pinned → `core::simd` + `multiversion`. Always measure and inspect `cargo asm`.
