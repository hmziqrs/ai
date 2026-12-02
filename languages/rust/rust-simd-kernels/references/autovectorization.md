# Autovectorization — Diagnose, Unblock, and Verify (Rung 1)

rustc relies on LLVM's `loop-vectorize` (regular-stride loops with provable trip counts) and `slp-vectorizer` (straight-line ops). **Vectorization only runs at `opt-level` 2 and 3** (zero vector ops at 0, 1, `s`, `z`).

## Measured calibration probes (aarch64 / x86_64, `opt-level = 3`)
| Probe | Outcome | Lesson |
|---|---|---|
| `out[i] = a[i] + b[i]` (`zip` or raw index) | Vectorized (`fadd.4s`) | Modern LLVM hoists simple bounds checks |
| `f32` dot `s += a[i]*b[i]` | **Muls vectorize, adds stay scalar** (0 `fmla.4s`; x86 `+avx2` stays scalar) | Classic FP-reduction failure; remark says "vectorized" for muls — **read the asm** |
| `s.algebraic_add(x.algebraic_mul(y))` | Vectorized + FMA (`fmla` / `vfmadd`) | Rust 1.98+ opt-in for FP reassociation & FMA |
| Integer wrapping reduction | Vectorized (`add.2d`) | Integer reassociation is free |
| Gather `a[idx[i]]` | Not vectorized (0 `vgather`) | Restructure to SoA/contiguous |
| `u8 * u8` dot | Vectorized (`udot.4s` on darwin) | `dotprod` is in `aarch64-apple-darwin` baseline |

## Floats & FMA contraction
- **No automatic FMA contraction**: `a[i]*b[i] + c[i]` under `+avx2,+fma` emits separate `vmulps` + `vaddps`. Use `f32::mul_add` (behind `#[target_feature(enable = "fma")]`, otherwise calls libm `fmaf`) or `algebraic_mul`/`algebraic_add` (Rust 1.98+):
```rust
pub fn dot_algebraic(a: &[f32], b: &[f32]) -> f32 {
    a.iter().zip(b).fold(0.0f32, |acc, (&x, &y)| acc.algebraic_add(x.algebraic_mul(y)))
}
```
- **Multiple accumulators**: FP add latency (3–4c) > throughput (0.25–1c); unroll into independent accumulator chains (or use `algebraic_*`). Generalize strength-reduced recurrences to larger strides.

## Structural blockers & rung-1 rewrites
- **Data-dependent exits**: search loops with `break` never autovectorize reliably. Rewrite to branchless fixed-chunk OR-reductions / accumulated masks (`casefold`: removing `if *b >= 0x80 { break }` unlocked 16-byte NEON >45 GiB/s vs ~2.6 GiB/s).
- **Hoist bounds checks** (~80% of inner-loop safety checks block autovec):
  - Pre-slice all inputs to equal length: `let (a, b) = (&a[..n], &b[..n]);` or hoist `assert!(xs.len() == N)`.
  - Two-step reslice `&v[i..][..n]` instead of `&v[i..(i+n)]` (avoids overflow check).
  - Use `1..(n+1)` instead of `1..=n`; mask power-of-two tables `table[i & (N - 1)]`.
  - Last resort: `unsafe { core::hint::assert_unchecked(a.len() == b.len()) }` (stable 1.81, UB if false).
- **Explicit tails**: prefer `slice::as_chunks::<8>()` (stable 1.88) or `chunks_exact(8)`:
```rust
let (chunks, rem) = data.as_chunks::<8>();
for chunk in chunks { /* fixed-width inner loop */ }
```
- **Avoid `&mut` iterator/borrowing chains** through loops (can inhibit LLVM alias analysis), reverse buffers before loops instead of `.rev()` on one input, and avoid `#[repr(packed)]` on hot structs.
- **Keep conditionals select-shaped** (avoid control-flow jumps); **SWAR** (Mycroft 9-op `u64` scan: `!c & ((c - 0x2020..20) | ((c ^ mask) - 0x0101..01)) & 0x8080..80`) can beat SIMD on short inputs.
- **Silent non-inline failure**: intrinsic wrappers without matching `#[target_feature]` become real `call`s — grep `cargo asm` for `call`.

## Inspection, flags, & CI regression gates
```sh
cargo asm --lib kern_sum --rust --intel --mca
RUSTFLAGS='-C remark=loop-vectorize -C debuginfo=1' \
  CARGO_PROFILE_RELEASE_CODEGEN_UNITS=1 cargo build --release
```
- Multi-CGU builds print **0 remarks** (need `codegen-units=1` or `lto=off`). Small leaf `pub` fns inline cross-crate and vanish from `cargo asm` unless marked `#[inline(never)]` or `#[unsafe(no_mangle)]`.
- **Diagnostic LLVM knobs**: `RUSTFLAGS='-C llvm-args=-force-vector-width=8'` (or `-force-vector-interleave=N`, `-tail-folding-policy=dont-fold-tail`). Diagnostic only, don't ship.
- **"Native made it slower" diagnosis**: `diff -u <(rustc --print cfg) <(rustc -Ctarget-cpu=<cpu> --print cfg)` and bisect `+feature` flags or `-Ztune-cpu=<cpu>`.
- **CI gate**: grep release `cargo asm` output for expected vector instructions so compiler upgrades don't silently scalarize hot loops.
- **ISA floor config** (`.cargo/config.toml`):
```toml
[target.'cfg(target_arch = "x86_64")']
rustflags = ["-C", "target-cpu=x86-64-v3"] # only when fleet floor guarantees AVX2
```
- **When rung 1 is exhausted**: if data-dependent exits, cross-iteration dependencies, strict IEEE float order, or unfixable gathers remain, move to rung 2 (`references/portable-simd.md`), rung 3 (`references/intrinsics.md`), or rung 4 (layout).
