---
name: rust-simd-kernels
description: Write, port, and debug SIMD/vector kernels in Rust when crates and autovectorization fall short. Covers autovec diagnosis, portable SIMD (wide/pulp/fearless_simd/rten-simd), core::arch + runtime dispatch, ISA stability, audio DSP, and GPU-offload rules.
---

# Rust SIMD Kernels — Write, Port, and Verify Vector Code

Use this skill only when no existing crate covers the operation (`rust-simd-crates`) and the loop is compute-bound (`rust-superopt`). Work one rung at a time and stop at the target.

## Routing
| User asks about | Route to |
|---|---|
| Autovectorization diagnosis, `core::arch`, `wide`/`pulp`/`fearless_simd`/`rten-simd`, ISA stability, GPU offload | **stay here** |
| Existing SIMD crate swap (`simd-json`, `memchr`, `zlib-rs`, etc.) | `rust-simd-crates` |
| Generic make-it-faster triage, profiling, PGO/BOLT, release flags | `rust-superopt` |
| `rayon`, false sharing, thread pinning, cache blocking | `rust-parallel-cache` |
| Compact bitsets, roaring bitmaps, rank/select | `rust-succinct-structures` |
| Thread-per-core / service architecture | `rust-fast-architecture` |

## Workflow spine
1. **Baseline**: keep a scalar reference forever as the parity oracle; benchmark release builds only (`criterion`).
2. **Inspect**: `cargo asm --lib <fn> --rust` for `vaddps`/`vmulps`/`vfmadd` (x86) or `fadd.4s`/`fmla` (aarch64). Compare optimized levels 2 and 3 for the target. Level `"z"` disables loop autovectorization, and vector instructions can still be emitted for explicit SIMD or copies.
3. **Diagnose**: use `-C remark=loop-vectorize -C debuginfo=1` with `lto = "off"` for the diagnostic build. Cargo's `lto = false` still permits local ThinLTO across codegen units, which can suppress these remarks. Inspect the assembly too (`f32` dots often vectorize muls while keeping adds scalar).
4. **Climb the ladder** (below), re-benchmarking each rung.
5. **Verify**: test unaligned and non-multiple lengths, tiny inputs, and edge floats (`0.0`, `-0.0`, `MIN/MAX`, `INFINITY`, `NaN`). Inspect the hot loop and remainder in the shipping assembly. A vector load or multiply alone does not establish a vectorized reduction. Benchmark around the scalar/SIMD crossover.

For a hand-vectorized patch, keep the dispatch wrapper, scalar implementation, and full-width kernel independently testable. Prove that the public wrapper selects a supported backend and that tests can force the scalar branch. Check lengths below, at, and above the vector width, an offset subslice, and realistic large inputs. Compare the measured shipping artifacts rather than extrapolating a large-buffer result to short inputs.

## Floating-point contract

- For reproducible results, keep the agreed operation/rounding order and avoid fused multiply-add or reassociation unless the contract calls for them. If output includes NaN bit patterns across targets, define a canonical representation. Test signed zeros and the relevant floating-point environment.
- For approximate results, specify absolute as well as relative error near cancellation. Decide how NaN, infinity, signed zero, and subnormals are handled. Use an explicit bounded algorithm when an error guarantee is required. Rust's `algebraic_*` permits nondeterministic reassociation and does not promise a numerical error bound. [Rust floating-point algebraic operators](https://doc.rust-lang.org/std/primitive.f32.html#algebraic-operators)
- Use `|actual - reference| <= atol + rtol * |reference|` only if those tolerances represent the domain's contract. Pick them from product error limits and verify against a wider-precision reference. Values near zero and overflow candidates need explicit cases. Keep exceptional inputs on a defined path if the SIMD algorithm assumes finite intermediates.
- Feed full-width chunks to unaligned loads unless alignment is established, then handle the remainder without touching past either slice. Validate length compatibility at the boundary. Evaluate the same contract on the forced scalar fallback and on offset subslices.

```sh
# Inspection commands
cargo asm --lib kern_sum --rust --intel --mca
RUSTFLAGS='-C remark=loop-vectorize -C debuginfo=1' \
  CARGO_PROFILE_RELEASE_LTO=off cargo build --release
```

## The intervention ladder
| Rung | Approach | Cost | Reference |
|---|---|---|---|
| 0 | Flags: `-C target-cpu=native` (local only) or `x86-64-v2/v3/v4` floor, `lto`, `codegen-units=1` | ~zero | `rust-superopt` `release-flags.md` |
| 1 | Autovectorizer-friendly scalar rewrite (`as_chunks`, `algebraic_add`) | low | `references/autovectorization.md` |
| 2 | Portable SIMD: `wide`/`pulp`/`fearless_simd`/`rten-simd` (stable) or `core::simd` (nightly) | medium | `references/portable-simd.md` |
| 3 | Arch intrinsics (`core::arch`) + `#[target_feature]` + runtime dispatch | high | `references/intrinsics.md` |
| 4 | Layout/algorithm: SoA, 1024–2048-elem OLAP batches, selection vectors, avoid gathers | varies | `rust-parallel-cache` |

## Const-generic trip counts & layout rules
- **Const-generic trip counts**: `fn dot<const N: usize>(a: &[f32; N], b: &[f32; N])` eliminates guard loops and scalar tails when `N` is known at call sites (watch monomorphization bloat):
```rust
pub fn dot<const N: usize>(a: &[f32; N], b: &[f32; N]) -> f32 {
    a.iter().zip(b).fold(0.0, |acc, (&x, &y)| acc.algebraic_add(x.algebraic_mul(y)))
}
```
- **Layout & batch rules**: LLVM can vectorize indirect loads and stores when its cost model predicts a win. Inspect the generated loop and measure it against contiguous access. Try SoA, two contiguous slices for ring buffers, or splitting hot and cold state. Size OLAP batches against the bytes touched by the hot columns and the effective cache budget. [LLVM gather and scatter vectorization](https://llvm.org/docs/Vectorizers.html#scatter-gather)
- **Audio/DSP kernels**: process planar (interleave only at device boundary), flush denormals once at setup (FTZ+DAZ or per-block `is_subnormal()`), and size blocks for lane width / FFT (`references/audio-dsp.md`).
- **Comparator-generic kernels**: when branches/generics block lanes, buy ILP with branchless code (`ipnsort` pattern).
- **Production kernel shapes (`references/intrinsics.md`)**: L2/L3 offset-table lookups, 128 B token-position bitmaps + `TZCNT`, NEON nibble-split `vqtbl1q_u8` + `vmull_p64`, AVX-512 `vpcompressd` to register + overlapping store, fixed-size `&[u32; 128]` branchless binary search (`cmov`), and `B=12` register-budgeted FFT columns.

## When to stop
- **Stop at the target, not the maximum**: each rung adds maintenance cost and Amdahl caps the overall win.
- **Autovectorization must survive toolchain changes**: gate on the named kernel's hot loop and reduction in CI. Inspect the loop body and backedge, because an isolated vector instruction in setup, a copy, or an unrelated function can pass a whole-artifact grep.
- On x86, packed `vmulps`/`vaddps` versus scalar `vmulss`/`vaddss` distinguish operations even when both use `xmm`. A packed multiply with a chain of scalar adds is not a packed reduction. Use the loop-vectorizer remark to explain transformations to a scalar source loop, and inspect the actual deployed kernel and tail for hand-written intrinsics. When the stable toolchain emits no remark, inspect release assembly directly and report the limit of the diagnostic.
- **Intrinsics don't scale across ISAs**: 3 algorithms × 5 ISAs × 2 types = 30 kernels; move to rung 2 if supporting >2 ISAs.

## Mixed precision: store narrow, compute wide
- **DRAM-bound**: storing `f16`/`bf16`/`int8` boosts element rate (~1.8×/1.6×/3.4× vs `f32`); vectorize `f16→f32` (`vcvt`), while `bf16→f32` is a ~free shift.
- **Compute-bound**: x86 F16C is conversion-only (needs AVX-512 FP16 for `f16` math); `aarch64-apple-darwin` enables `dotprod` and `fp16` by default (`vfmaq_f16` stable 1.94, `vdupq_n_f16` still nightly). Pre-VNNI x86 `VPMADDUBSW` saturates without 7-bit range reduction.

## When to stop CPU SIMD and move to GPU
Estimate **arithmetic intensity** (`FLOPs / bytes`) at the memory boundary that limits the kernel. The balance point depends on the target's compute rate and bandwidth. [GPU roofline guide](https://docs.nvidia.com/nsight-compute/ProfilingGuide/index.html#roofline-charts)
- **Break-even**: compare end-to-end CPU and GPU latency over representative input sizes. Include upload, launch, synchronization, and readback where applicable. Measure device-resident batches separately when the application can reuse buffers. Unified memory can still incur synchronization and shared-bandwidth costs.
- **Route map**:

| Target | Pick | Notes |
|---|---|---|
| Cross-platform compute | `wgpu` (WGSL) | Check `subgroup_min/max_size`; default 256 invocations / 128 MiB buffer limits; WGSL `mat3x3` = 48 B |
| NVIDIA-only + CUDA libs | `cudarc` | Direct CUDA driver/cublas bindings |
| Write-once autotuned kernels | `CubeCL` (`#[cube]`) | Targets CUDA/HIP/Metal/Vulkan/WebGPU/CPU |
| Rust shaders | `rust-gpu` / `cuda-rust` | `rust-gpu` is nightly/experimental |

## Stable vs nightly & platform facts
| Milestone / Feature | Status | Notes |
|---|---|---|
| `assert_unchecked` / `wasm32` `relaxed-simd` | **1.81 / 1.82** | Length proofs / opt-in wasm SIMD |
| Safe `#[target_feature]` fns / safe compute intrinsics | **1.86 / 1.87** | Non-pointer `std::arch` intrinsics |
| `slice::as_chunks` / AVX-512 (`F/VL/BW/DQ/CD`) | **1.88 / 1.89** | Clean tail split / full AVX-512 on stable |
| `vaddq_f16` / `vdotq_s32` | **1.94** / **1.98** | NEON `fp16` (1.94) / NEON `dotprod` (1.98) |
| `algebraic_add` / `algebraic_mul` | **1.98** | Stable FP reassociation + FMA |
| `core::simd` / SVE / SME / AMX / AVX10 / RVV | **nightly** | `#86656`, `#145052`, `#150244`, `#126622`, `#138843`, `#150257` |

- **x86_64 deployment**: check the chosen target's default features with `rustc --print cfg --target <triple>`. Gate AVX2 with `is_x86_feature_detected!` and cache dispatch, or raise the shipping CPU floor to `x86-64-v3` after verifying the fleet.
- **Double-pump map (`references/hardware-costs.md`)**: Zen 4 double-pumps 512-bit over 256-bit; Zen 5 desktop/server is full 512-bit except stores; **Zen 5 mobile is 256-bit**; consumer Intel Lion Cove & E-cores have no AVX-512 (E-cores double-pump AVX2).
- **Permutes & denormals**: cross-lane `vpermd` is cheap on Zen 4/5 & Apple NEON (`TBL`/`ZIP` near-free), half-rate on Intel ICL–MTL P-cores; `vhaddps` is always slow (use vertical-add + extract after loop). Denormals cost 124–284 cycles on pre-Skymont Intel cores; Skymont & Zen have fast paths.

## Picking a portable-SIMD layer (rung 2, stable)
| Crate | Dispatch | Pick when | Watch out |
|---|---|---|---|
| `wide` | build-time only | you control build flags, want low friction | incompatible with `multiversion`; unspecified trig precision |
| `pulp` | runtime (`Arch::new`) | CPU kernels (`faer`-proven) | native width only; sparse docs; intrinsics must stay in `isa.vectorize(...)` |
| `fearless_simd` | `Level` token + `#[simd]` | all-in-one runtime multiversioning | `simd: S` boilerplate; no trig; benchmark vs `pulp` |
| `rten-simd` | runtime (`SimdOp` trait) | plain stable multiversioning without DSL | MSRV 1.94 |
| `macerator` | runtime | element-type generics | drops safe intrinsic access; MSRV 1.94 |
| `archmage` | CPU-tier token + `incant!` | `#![forbid(unsafe_code)]` intrinsics | audit kernels (`magetypes` sibling excluded in survey) |
| `core::simd` | pairs with `multiversion` | nightly-only | `#86656` API churn; `sin()` is scalar libm per lane |

Avoid `simdeez` and `thermite` (correctness/AI-driven concerns).

## Reference files
- `references/autovectorization.md` — LLVM passes, measured probes, `algebraic_*`, bounds-check & branchless rewrites, CI asm grep.
- `references/portable-simd.md` — dispatch internals (`pulp`/`fearless_simd`/`wide`/`rten-simd`/`archmage`), `multiversion`, `memchr` `Vector` trait, `core::simd`.
- `references/intrinsics.md` — `#[target_feature]` safety, dispatch skeleton, C-intrinsic porting, ISA family map, gather/compress/production recipes.
- `references/stability-matrix.md` — per-target baselines, tracking issues, runtime detection cost, AVX-512/SVE/SME/wasm matrices.
- `references/hardware-costs.md` — µarch latency/throughput tables, shuffle/port economics, denormal cycles, vendor-manual policies.
- `references/audio-dsp.md` — planar layout, denormal flushing, SIMD/FFT block sizing, `assert_no_alloc`, `cpal` footgun.
