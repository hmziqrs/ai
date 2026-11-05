---
name: rust-simd-kernels
description: Write, port, and debug hand-written SIMD/vector kernels in Rust when crates and the autovectorizer are not enough. Use when the user asks "why didn't this vectorize" or "check if this loop vectorizes", wants to hand-write an AVX2/NEON/AVX-512/SVE/AMX kernel, port C intrinsics to Rust, use std::simd / core::simd / wide / pulp / fearless_simd / rten-simd / multiversion, add runtime dispatch with is_x86_feature_detected! or #[target_feature], verify vector codegen with cargo-show-asm / llvm-mca / LLVM remarks, needs the GPU-offload decision (wgpu vs cudarc vs staying on CPU SIMD), or asks "is AVX-512 / SVE / AMX / SME stable in Rust yet". Does NOT fire on picking an existing SIMD-accelerated crate (that is rust-simd-crates), generic make-it-faster triage and benchmarking discipline (rust-superopt), rayon/cache/pinning (rust-parallel-cache), or service architecture (rust-fast-architecture).
---

# Rust SIMD kernels — write, port, and verify your own vector code

You are here because an existing crate does not cover the operation and the
compiler's autovectorizer is not enough. Work the intervention ladder below one
rung at a time, re-benchmarking after each, and stop the moment you hit the
target — every rung you climb adds code that must be maintained, ported, and
proved correct.

Provenance: compiler facts were re-verified on rustc 1.99.1 / LLVM 23.1.1 and
nightly 1.101.0 (2026-11-05). Survey, HN, and crate-source claims were re-checked
then too. Quotes credited to r/rust usernames come from the 2025 survey thread,
which could not be re-fetched, so treat those as reported.

Evidence labels used below: `[local]` = measured on Apple M3 Max with the rustc
version given; `[3p]` = independent third party; `[vendor]` = vendor- or
author-reported, not reproduced; `[source]` = read from source code or a manual.

## Scope and routing

Hand-writing kernels is the last resort of the SIMD world. Route out first:

- "Is there a crate that does X with AVX2/NEON?", "faster JSON/hashing/
  UTF-8/base64/CRC" → **rust-simd-crates** (adopt before writing; runtime-
  dispatched stable crates cover most byte-shaped work).
- "Make this faster" with no vector angle yet → **rust-superopt** (it owns
  benchmark-first discipline, compute-vs-memory-vs-lock-vs-IO triage, and
  profiling; it routes back here when the lever is vectorization).
- "Parallelize with rayon", "false sharing", "pin threads", "E-cores" →
  **rust-parallel-cache** (SIMD within a chunk, threads across chunks).
- Popcount/rank/select-heavy bitset kernels → **rust-succinct-structures**
  (swapping the structure usually beats writing the kernel).
- Thread-per-core / service design → **rust-fast-architecture**.

This skill owns: autovectorization diagnosis, portable-SIMD layer choice,
`core::arch` intrinsics, `#[target_feature]` + runtime dispatch, multiversioning,
C-intrinsic ports, and the per-ISA stability questions.

## Step 0 — confirm hand-written SIMD is the right answer

- **Check for a crate first.** memchr-class byte search, JSON, UTF-8, hashing,
  CRC, compression, FFT, BLAS all have runtime-dispatched stable crates (see
  rust-simd-crates). Hand-written kernels are for the operations nobody shipped.
- **Confirm the loop is compute-bound.** Wider vectors multiply arithmetic
  throughput; they do nothing for code waiting on memory, locks, or I/O. If a
  loop already streams at memory-bandwidth speed, rungs 2–3 cannot help — fix
  layout (rung 4) or leave it alone.
- **Respect the counter-case.** A practitioner rebuttal worth remembering
  (valarauca14, r/rust thread on the state of SIMD): compilers legitimately
  decline to vectorize because packing/unpacking, swizzling, loss of out-of-order
  execution from false dependencies, and cross-domain data movement have real
  costs. Sometimes the scalar code is not the enemy.

## The workflow spine

1. **Baseline.** Write a correct scalar reference and a criterion benchmark.
   The scalar version stays in the codebase forever as the parity oracle.
   Record the number. Benchmark release builds only.
2. **Inspect what LLVM already does** before writing any vector code:
   `cargo asm` (cargo-show-asm) or godbolt.org. Look for `vaddps`/`vmulps`
   (x86) or `fadd.4s`/`fmla` (aarch64). Vectorization only happens at
   opt-level 2 or 3 (measured: zero vector instructions at 0, 1, `s`, and `z`);
   Cargo's release profile defaults to 3, so plain `cargo build --release`
   already tries.
3. **Diagnose.** If not vectorized (or vectorized wrongly), get the reason with
   `-C remark=loop-vectorize -C codegen-units=1` (default multi-CGU builds print
   nothing) and fix the loop shape — see references/autovectorization.md. Community consensus: there is no mechanism
   to *guarantee* autovectorization, so verification is mandatory, not optional
   ("even something as simple as a dot product often fails to auto-vectorize" —
   Western_Objective209; autovec is "simply a nice surprise gift from the
   compiler" — iwxzr).
4. **Climb the ladder** (below) one rung at a time; re-benchmark after each.
5. **Verify correctness** — parity tests against the scalar oracle at lengths
   that are *not* multiples of the lane count, plus edge values (0, MAX, NaN
   for floats). Measurement and parity-test discipline live in
   rust-superopt's references.
6. **Verify the codegen in the shipped artifact.** Confirm the vector
   instructions appear in the final binary, and that distributable builds use
   runtime dispatch, not a hard ISA requirement.

## The intervention ladder (least → most invasive)

| Rung | Approach | Cost | Read first |
|------|----------|------|-----------|
| 0 | Compile flags: `-C target-cpu=native` (local only), `x86-64-v2/v3/v4` floor, LTO, `codegen-units=1` | ~zero | this file |
| 1 | Autovectorizer-friendly scalar rewrite | low | references/autovectorization.md |
| 2 | Explicit portable SIMD: `wide`/`pulp`/`fearless_simd`/`rten-simd` (stable) or `core::simd` (nightly) | medium | references/portable-simd.md |
| 3 | Arch intrinsics (`core::arch`) + `#[target_feature]` + runtime dispatch | high | references/intrinsics.md |
| 4 | Algorithmic/layout: SoA, blocking for cache, gather→restructure, tables | varies | this file + rust-parallel-cache |

**Rung 0 specifics.** `-C target-cpu=native` is fine for local experiments and
never for binaries that leave the machine ("crash or misbehave" on CPUs lacking
the features). The shippable middle ground between plain x86_64 and per-feature
enables is `-C target-cpu=x86-64-v2/v3/v4` — raise the whole baseline only when
you know the deployment floor (some games now ship AVX2-hard; RHEL 10 requires a
whole-distro v3 baseline; Canonical planned opt-in amd64v3 package variants for
Ubuntu 26.04 while keeping plain amd64 as the default; press reports put Windows 11
24H2's floor at SSE4.2 plus POPCNT, about x86-64-v2, though Microsoft's processor
pages do not state it). Project-wide flags belong in `.cargo/config.toml`
(`build.rustflags` or `target.'cfg(target_arch = "x86_64")'.rustflags`), never
in ad-hoc command lines. Details and gotchas: references/autovectorization.md;
the full per-platform release matrix (macOS verified defaults, Windows, and
the whole WebAssembly pipeline with its engine/release-cycle picture) lives in
the `release-flags.md` reference in rust-superopt.

**Rung 1 addendum — const-generic trip counts.** A `const N` trip
count is a compile-time fact the vectorizer exploits for free: `fn
dot<const N: usize>(a: &[f32; N], b: &[f32; N])` with a plain loop compiles
`dot::<4>` to one `fmul.4s` and `dot::<64>` to 16 `fmul.4s` with **zero branches**
— no scalar tail, no guard loop — while the same body over a runtime-length `&[f32]`
keeps a guarded loop plus scalar remainder [local, asm, rustc 1.99.1/aarch64]. The
adds in all three stay scalar (4 and 64 `fadd`), the float-reduction limit covered in
references/autovectorization.md. Use
fixed-size `[T; N]` parameters (not slices) and per-N kernels when N is
known at the call site; the cost is code size per N (the monomorphization
tax — rust-superopt's "Types, indirection, and containers" section).

**Rung 4 reminder.** Measured: gathers (`a[idx[i]]`) do not vectorize (zero
`vgather` emitted under `+avx2`). Survey-reported for AVX-512 (the author
believes it takes `-C target-cpu=` to hit, not extensively tested): LLVM sometimes
emits scatter/gather that is 1.75× (Intel) to 4× (AMD) *slower* — restructure the
layout instead of forcing lanes. Two 2026
author-reported layout rules (0xItsss's Quince trading-engine post-mortem,
https://habr.com/ru/articles/1064622/): **give SIMD two contiguous slices
instead of copying a ring-buffer window** (preserve logical numbering across
wrap-around), and **split hot/cold state so SIMD isn't accelerating code that
is losing to L1 misses anyway** — fix the cache behavior before the
instruction mix. The vendors' gather decision table (when a gather *is* right:
≥4 elements with unknown masks or a vectorized index calculation, dword indices,
hoisted, destination pre-zeroed)
is in references/intrinsics.md.

**Batch sizing (the OLAP constant).** When a kernel streams whole
columns, process **1024–2048-element batches** so all live vectors stay in
cache — MonetDB/X100's measured optimum was ~1000 tuples with "all values
between 128 and 8K" working well and deterioration once intermediates exceed
cache; DuckDB's default STANDARD_VECTOR_SIZE is 2048 tuples. The batch-size budget is
`total vector width × batch ≤ cache`. Filters should emit **selection
vectors** (`Vec<u32>` row indexes + count, chained across conjunctions)
rather than materialized boolean output — and since gathers don't
vectorize, restructure so surviving lanes are consumed contiguously.
(Boncz et al., CIDR 2005, https://www.cidrdb.org/cidr2005/papers/P19.pdf ;
Sompolski et al., DaMoN 2011, https://cse.hkust.edu.hk/damon2011/proceedings/p5-sompolski.pdf ;
https://duckdb.org/docs/current/internals/vector.html)

**Audio/DSP kernels** follow three extra rules this skill family keeps in
references/audio-dsp.md: planar (non-interleaved) processing with
interleaving only at the device boundary; denormals killed deliberately and
once at setup (MXCSR FTZ+DAZ / FPCR, or a portable per-block
`is_subnormal()` flush of IIR state — mind the Rust FP-environment UB
tension, rust#123123); and block sizes chosen for the lane count and the FFT
(64-sample f32x8 blocks; FFT length = 2× chunk, chunks as powers of two or
small-prime products).

**Production-proven kernel shapes** — vendor-/author-reported
production measurements; full recipes in `references/intrinsics.md` §
"Production war-story kernels": branchless multi-way lookup via offset tables over distinct-byte
remapping sized to L2/L3 (Cloudflare WAF, 5.66–12.09×); token-position
bitmaps for two classes over 128 B windows walked with TZCNT (PicoHTTPParser
AVX2, 1.68–1.79×); NEON nibble-split classification + prefix-XOR quote
parity via one `vmull_p64`; AVX-512 compress-store index output (author-
measured on Skylake: 8.6B u32/s vs 170M/s scalar); and the fixed-size
branchless binary search (`&[u32; 128]`
+ `(start, len)` → 7 unrolled comparisons, ~9.55 cycles est.) when the data
is a sorted block.

**When to stop SIMD and move to the GPU.** The gate is arithmetic
intensity (FLOPs ÷ bytes moved): below ~10 FLOPs/byte the kernel is
memory-bound and GPU speedup is capped at the GPU:CPU **bandwidth** ratio
(~5× discrete, ~2× integrated), not the compute ratio. The break-evens here are
[vendor], from a WebGPU GEMM write-up that describes the author's own dispatch
scorer: memory-bound work breaks even at ≈800k–1.2M elements (~4 MB) on discrete
GPUs and 2–4M on integrated, with WebGPU dispatch at 0.03–1.1 ms and PCIe at ~0.2 ms
per 4 MB. GEMM crossover vs 8-thread CPU BLAS: 64×64 (524K FLOPs) → CPU wins;
128×128 (4.2M FLOPs) → ~1.2×; 2048² → ~22×. For scale, a CUDA launch adds on the
order of 10 µs [vendor, Modal]. Shape rules: read `AdapterInfo::subgroup_min_size`
and `subgroup_max_size` before sizing workgroups; wgpu 30's default limits cap
`max_compute_invocations_per_workgroup` at 256 and
`max_storage_buffer_binding_size` at 128 MiB [source], so split bigger datasets; and
WGSL struct padding differs from Rust (`mat3x3<f32>` is 48 bytes vs 36 for
`[[f32; 3]; 3]` — validate field offsets in tests). GPU vectorization gains
"saturate around 128 bits, which matches the width of a global memory load" while CPU
SIMD keeps gaining to AVX-512 widths (CubeCL). Apple-Silicon exception
[vendor]: unified memory removes the PCIe tax — an M3 Max SDF kernel ran
1.4 ms on GPU vs 5–6 ms for ISPC SIMD + threading on CPU, and the algorithm change
(jump flooding, ~21× on GPU) mattered more than the hardware. Route map:
cross-platform = **wgpu 30** WGSL compute; NVIDIA-only + existing CUDA
libs = **cudarc 0.19.10**; write-once autotuned kernels = **CubeCL**
(`#[cube]` → CUDA/HIP/Metal/Vulkan/WebGPU/CPU); Rust-instead-of-WGSL is still
early: rust-gpu 0.11 pins a nightly and its README says it is not yet
production-ready, and NVIDIA's cuda-rust repo carries cuda-oxide (pinned stable rustc
1.99.1) and cutile-rs (stable 1.89+) with no independent benchmarks cited here.
https://ayoob.ai/blog/webgpu-matrix-multiplication-gemm-arithmetic-intensity ;
https://bhavana.io/bridging-the-cpu-gpu-divide-experimenting-with-ispc-and-compute-shaders/ ;
https://modal.com/gpu-glossary/perf/overhead ;
https://github.com/tracel-ai/cubecl ; https://docs.rs/wgpu/latest/wgpu/struct.Limits.html ;
https://www.w3.org/TR/WGSL/ ; https://github.com/NVIDIA/cuda-rust

**Mixed-precision kernels: store narrow, compute wide.** Narrow
storage pays where the kernel is DRAM-bound (1.82× f16 / 1.62× bf16 / 3.44×
int8 element-rate vs f32, [local] 12-thread M3 Max, not re-run in 2026-11);
cache-resident and compute-bound it pays only what narrow *arithmetic* gives
— nothing on x86 without AVX-512 FP16, where F16C converts but cannot compute.
Conversion costs measured on the same host: f16→f32 scalar loop 3.6 el/ns vs NEON `vcvt`
18.8 (5.2×) — always vectorize the conversion; **bf16→f32 is ~free even
scalar** (a 16-bit shift; bf16 trades f16's 8× finer precision for f32's
exponent range). Two verified platform facts: `aarch64-apple-darwin` enables
**dotprod and fp16 target features by default** — check
`cfg!(target_feature = "dotprod")` before hand-writing SDOT kernels; the
autovectorizer already emits SDOT from a plain i8 dot loop there (measured on
1.99.1), while `aarch64-unknown-linux-gnu` enables only `neon`. And the f16
intrinsic set now straddles the stability line (compile-checked on 1.99.1
stable): the *arithmetic* — `vfmaq_f16`, `vaddq_f16`, `vmulq_f16` — is
**stable since 1.94** (`stdarch_neon_fp16`, needs `neon`+`fp16`), while
part of the set is still gated (`stdarch_neon_f16`, rust#136306 —
`vdupq_n_f16` still fails E0658 on the same compiler; mind the near-twin
feature names), so verify the exact intrinsic you need. gemm's f16 GEMM
computes into an f32 accumulator (`MixedSimd<f16,f16,f16,f32>`) — store
narrow, compute wide, this section's own theme. Int8 without dot
instructions can be a pessimization *and* a saturation hazard (pre-VNNI
x86 VPMADDUBSW → 7-bit
range-reduced quantization, rten docs).
https://docs.rs/half/latest/half/ ;
https://github.com/robertknight/rten/blob/main/docs/quantization.md ;
https://github.com/sarah-ek/gemm/blob/main/gemm-common/src/simd.rs

**Comparator-generic kernels: buy ILP, not lanes.** ipnsort — the
Rust std unstable sort — deliberately targets instruction-level parallelism
with branchless code instead of vectorization, because explicit
vectorization "limits the applicability to a narrow set of built-in types
and doesn't support user-defined comparison functions" (ipnsort
introduction); its *optimized* branchless Lomuto-cyclic partition —
comparison with the pivot, two unconditional copies, one branchless
pointer increment; the writeup's optimization drops the unoptimized
variant's pointer-select via a left-to-right gap overwrite — made the
whole sort 2–3× faster on random u64 than the branchy version (3.7–3.9×
for the partition in isolation), and partition choice alone spans ~3–5×
end-to-end across µarchs (2.92× Haswell to 5.06× Firestorm)
[vendor]. Transferable rule: when the data-parallel story is
blocked (generics, branches, serial dependence), attack branch mispredicts
instead of lanes.
https://github.com/Voultapher/sort-research-rs/blob/main/writeup/ipnsort_introduction/text.md ;
https://github.com/Voultapher/sort-research-rs/blob/main/writeup/lomcyc_partition/text.md

## Stable vs nightly — the decision, 2026 edition

Stable Rust now covers far more of this space than folklore admits:

| Capability | Since | Notes |
|---|---|---|
| Autovectorization at opt-level 2/3 | always | verify it happened; see autovectorization.md |
| `core::hint::assert_unchecked` for length proofs | **1.81** | commonly mis-dated to 1.79 |
| Safe fns carrying `#[target_feature]` | **1.86** (2025-04-03, PR #134090) | commonly mis-dated to 1.87 |
| Most `std::arch` intrinsics callable in safe code (features enabled) | **1.87** | intrinsics "which don't take pointer arguments" |
| `slice::as_chunks` | 1.88 | the cleaner `chunks_exact` successor |
| AVX-512 `target_feature` **and** intrinsics (F/VL/BW/DQ/CD) | **1.89** (Aug 2025) | compile-verified on stable |
| Float opt-in: `algebraic_add()` etc. | **1.98** (2026-08-20) | unblocks float-reduction autovec and permits FMA contraction |
| NEON intrinsics / `is_aarch64_feature_detected!` | 1.59 / 1.60 | aarch64 |
| `portable_simd` / `core::simd` | **nightly** | #86656, `needs-rfc`, API churning |
| SVE/SVE2 *intrinsics* | **nightly** | #145052 (attributes are stable) |
| SME/SME2 | **nightly** | #150244; no intrinsics module exists |
| Intel AMX, AVX10, RISC-V RVV intrinsics | **nightly** | #126622 / #138843 / #150257 |

Decision rule: **stable-first.** `wide`/`pulp`/`fearless_simd`/`rten-simd` +
`multiversion` + `algebraic_*` + (since 1.89) AVX-512 intrinsics cover nearly
every shippable kernel. Treat `core::simd` as a clearly-gated nightly sidebar:
the 2026 survey says it "still undergoes infrequent breaking API changes", and
paths bite (`use std::simd::SimdFloat` does not resolve; the trait lives at
`std::simd::num::SimdFloat`) — but if the user already runs nightly, note that
Chromium uses std::simd "trying to avoid the least stable APIs", and one HN
practitioner reports ~4 years on nightly std::simd at "~20x my scalar code, 5x
from just a naive translation".

The one-line nightly escape hatch on stable: SVE (and RVV) are reachable on
stable *through autovectorization only* — "excluding pure asm this is currently
the only way to use SVE in Rust" (top-voted comment, r/rust thread). Borne out on
1.99.1: `-C target-feature=+sve` autovectorizes to z-register ops with no warning;
`+v` on riscv64 compiles but warns about an unstable target feature.

## Platform facts that shape the kernel

- **x86_64 baseline is `fxsr, sse, sse2`** — nothing wider. Feature detection
  is an x86-only problem: 15% of x86 CPUs in the Firefox survey still lack AVX2
  (2026 survey's figure; its 2025 edition said only 75% had it). Steam's
  gaming-skewed survey, Oct 2026: AVX2 95.17%, AVX-512F 24.28%. Shippable binaries
  therefore need
  `is_x86_feature_detected!` runtime dispatch, multiversioning, or a
  `x86-64-v3`-floor build decision.
- **aarch64: NEON is mandatory, 128-bit, and never wider.** No runtime
  detection needed for NEON itself; only extensions (dotprod, fp16, i8mm, SVE)
  need `is_aarch64_feature_detected!`. Survey assessment: NEON is ≈AVX2-quality
  (same base64 algorithm ran 1.5–2× faster on NEON than AVX2, 2× slower than
  AVX-512).
- **AVX-512 downclocking is essentially over on current silicon** — but know
  the history before recommending zmm on old Intel: pre-Ice-Lake Intel reduced
  the frequency of *all* cores during AVX-512 (fixed in Ice Lake 2019; AMD never
  had the issue). 2021 Alder Lake shipped
  AVX-512 firmware-disabled, and it was physically fused off in 2022 steppings.
- **Zen 4 executes 512-bit ops on 256-bit units** ("double-pumping") — measured
  at uops.info: VADDPS ymm at 0.50 CPI vs zmm at 1.00 CPI on Zen 4 (one retire-µop
  occupying its 256-bit pipe for two cycles); Zen 5 does zmm at 0.50. The survey's
  verdict: Zen 4 "still smoked" Intel's native 512-bit hardware anyway. rustc's
  autovectorizer already follows the target CPU (measured on 1.99.1):
  `-C target-cpu=x86-64-v4`, `skylake-avx512`, and `icelake-server` stay on ymm;
  `znver4`, `znver5`, and bare `+avx512f,+avx512vl` use zmm. `#[target_feature]`
  rejects `prefer-256-bit`, and `cfg(target_feature = "prefer-256-bit")` compiles
  but evaluates false. Explicit 512-bit kernels pay on Zen 4/5 desktop and server
  parts and on Ice Lake+ Intel.
- **The 2026 double-pump map** (Agner Fog's microarchitecture manual, updated
  2026-05-23, plus uops.info): Zen 4 = 512-over-256 (1×512b load/clk, **512b store
  per 2 clk**); **Zen 5 desktop/server = full 512 except stores** (2×512b FMA and
  loads per clock, 1×512b store per clock); **Zen 5 mobile stays 256-bit** — "Mobile
  processors have 256 bits data width" (Agner ch. 25), so 512-bit ops run at half
  throughput there; consumer Lion Cove and all current E-cores have **no AVX-512**
  (and E-cores double-pump AVX2 itself, 256-over-128). Do not assume "Zen 5 =
  512-bit" for laptop fleets. Full measured table: references/hardware-costs.md.
- **Width surprises are real:** an HN datapoint reports f32x8 beating f32x4
  *even on 128-bit hardware*, and "For Zen5 you probably want to use f32x32"; the
  same thread calls going past native width "kinda just adding another round of
  loop unrolling. Sometimes it helps, sometime it doesn't". Measure widths; don't
  assume lane-count = register-width.
- **Permute economics flip between vendors** (uops.info, Dougall Johnson):
  cross-lane `vpermd` is full-rate on Zen 4/5 (lat 4, tp 0.50), half-rate on Intel
  P-cores from Ice Lake through Meteor Lake (lat 3, tp 1.00, the single port-5
  shuffle unit) and back to tp 0.50 on Arrow Lake-P, one per 2 clocks at lat 6 on
  Gracemont/Crestmont E-cores, one per clock on Skymont — and **near-free on Apple
  NEON** (TBL/ZIP/UZP/TRN/EXT all lat 2, 4/cycle on M1 P-cores). A transpose-heavy
  kernel that is marginal on x86 can be the right design on aarch64. Horizontal ops
  (`vhaddps`) cost ≥1.5–2 c/instr on **every** µarch measured — reduce with
  extract+vertical-add, once, after the loop. (references/hardware-costs.md)
- **Float gotchas travel with the silicon:** a denormal result from an FP multiply
  costs **132 cycles on Lion Cove, 124–127 on Redwood Cove, and about 284 on Crestmont
  E-cores, while Skymont and Zen have a fast path** (Chips and Cheese). The survey's
  "~30× Intel / ~2× AMD" therefore fits older Intel cores only. Benchmark with
  realistic magnitudes. (references/hardware-costs.md)
- **The vendors' own width policies (vendor-documented):** Intel's per-core AVX
  license model (L0 up to AVX2-light; L1 AVX2-heavy + AVX-512-light; L2
  AVX-512-heavy; up to 500 µs to grant, ~2 ms return timer; vendor-reported 1.3–1.5×
  DL-workload win for AVX-512-heavy *despite* lower clocks) — prefer 512-bit when
  vector ops dominate the instruction mix, expect ramp costs on bursty light usage.
  And Arm's Neoverse V3 guide lists **SVE at a 128-bit vector length**; the N3 and V2
  guides are transcribed as the same, but Arm's site refused a re-fetch. SVE on that
  cloud fleet is predication, not width, so size lane-count expectations accordingly.
  (Intel ORM 248966-051US §2.6.3:
  https://cdrdv2.intel.com/v1/dl/getContent/671488 ; Arm V3 SOG:
  https://documentation-service.arm.com/static/6734eb2627eda361ad4da4f4 ; full layer:
  references/hardware-costs.md § "Vendor-manual layer")

## Picking a portable-SIMD layer (rung 2, stable)

| Crate | Dispatch | Pick it when | Watch out |
|---|---|---|---|
| `wide` 1.7.1 | build-time only | you control build flags, want lowest friction | fundamentally incompatible with multiversioning; no generics (macro workaround); trig is real SIMD polynomial code, but its precision is "explicitly left unspecified" |
| `pulp` 0.22.3 | runtime (`Arch::new().dispatch`) | CPU kernels; proven by faer | native width only; sparsely documented; most verbose multiversioning; extra-feature intrinsics must run inside `isa.vectorize(...)` or performance "is awful" |
| `fearless_simd` 1.2.0 | one-time `Level` token + `#[simd]` | all-in-one with built-in multiversioning | see COI note below; no trig; `simd: S` boilerplate; MSRV 1.89 |
| `rten-simd` 0.27.0 | runtime, `SimdOp` trait | plain stable multiversioning without a macro DSL | MSRV 1.94; ML-runtime provenance |
| `macerator` 0.5.2 | runtime | you need element-type generics | used almost only through burn; drops safe intrinsic access; MSRV 1.94 |
| `archmage` 0.9.30 | CPU-tier token + `incant!` | unsafe-free intrinsics under `#![forbid(unsafe_code)]` | the survey reviews it but excludes its `magetypes` sibling as AI-driven, so read the kernels before adopting; MSRV 1.89 |
| `core::simd` | any (pairs with `multiversion`) | nightly-only | #86656, `needs-rfc`; `sin()` is scalar libm per lane (4 `bl _sinf` for f32x4, measured), the survey's "cardinal sin" |

**COI caveat (do not skip):** the 2026 survey's author (Shnatsel) is a
fearless_simd maintainer and says so in its opening paragraph. Authors of
std::simd, wide, pulp, and macerator reviewed a draft, but he kept editorial
control. Do not present fearless_simd superiority as settled fact. Evidence from
outside the survey: memchr-n, built on it, "tends to nearly always beat memchr" in
its own author's M1 Pro benchmarks (BurntSushi/memchr#241), and PhastFT uses it for
FFTs with no `unsafe` code on SSE4.2/AVX2/NEON/WASM.

**Avoid simdeez and thermite, and be wary of `magetypes`:** the 2026 survey excludes
all three as "primarily AI-driven" and calls simdeez and thermite "disconcertingly
buggy". A correctness bug (arduano/simdeez#131: "Tests check for ULP<=35, not
ULP<=3.5") was still open on 2026-11-05.

Full internals, dispatch mechanics, and the multiversion crate (0.9 syntax
`#[multiversion(targets("x86_64+avx+avx2"))]`) are in references/portable-simd.md.

## When to stop

- **Stop at the target, not at the maximum.** Each rung costs maintenance;
  Amdahl caps the payoff; an 8× kernel that is 10% of runtime is ~1.1× overall.
- **Autovectorization is a complexity cap, not a contract:** "If something
  vectorizes today that doesn't necessarily mean it still will in a year from
  now." Track it in CI by grepping cargo-show-asm output for the kernels that
  must stay vectorized (recipe in autovectorization.md).
- **Raw intrinsics do not scale across the matrix.** Shnatsel's cautionary
  arithmetic: "an FFT library that has 3 algorithms for 5 instruction sets and
  2 types… added up to 30 mostly handwritten implementations. And I gave up
  trying to optimize that." If you are on rung 3 for more than 1–2 ISAs,
  re-read rung 2.
- **Benchmarks are the ultimate judge** — asm inspection and llvm-mca estimates
  rank candidates; criterion on the user's payloads decides.

## Reference files

- **references/autovectorization.md** — read for rung 1 and for any "why
  didn't/does this vectorize" question: opt-level rules, measured probe
  behaviors (incl. the f32-dot muls-vectorize/adds-scalar trap), no-FMA-
  contraction, `algebraic_*`, bounds-check folklore **plus the measured
  safety-check cost and workaround catalog**, `assert_unchecked`,
  chunks_exact/as_chunks, the `&mut`-iterator gotcha, the casefold
  data-dependent-break ladder, the serde_json SWAR formula, matklad's
  Min-of-Three rules, the cross-language autovec receipts, toolchain and CI
  recipes.
- **references/portable-simd.md** — read for rung 2 and any crate from the
  table above: dispatch internals (pulp/fearless_simd/wide/rten-simd/archmage),
  multiversion 0.9 syntax and overhead, the memchr Vector-trait pattern and
  its six-point critique, the core::simd nightly section, and the
  cross-language design precedents (Java/.NET/Go/ISPC: two-level
  convergence, shape-portability contracts, tail ownership, timeline
  realism).
- **references/intrinsics.md** — read for rung 3, C-intrinsic ports, and all
  `#[target_feature]`/safety/detection questions: the 1.86/1.87/1.89 stability
  map, the UB rule and its wasm exception, aarch64 attribute-vs-intrinsics
  split, prefetch gotchas, Apple AMX/SME access, the compress/left-pack
  cookbook, the vendor gather decision table + G2S, and the
  production war-story kernel shapes (offset-table lookup, token bitmaps,
  NEON nibble-split + `vmull_p64` parity, compress-store index output,
  fixed-size branchless binary search) plus the RustFFT kernel-shape rules.
- **references/stability-matrix.md** — read for "is X stable yet / what's the
  baseline on Y": per-arch baselines, the nightly tracking-issue table
  (AMX #126622, AVX10 #138843, SVE #145052, SME #150244, RVV #150257,
  portable_simd #86656), the runtime-detection matrix, downclocking/width
  policy, SVE2/SME architecture facts, the wasm relaxed-simd browser matrix.
- **references/hardware-costs.md** — read before pricing any permute,
  horizontal reduction, width, or unroll-depth decision: the 2026
  double-pump map (incl. Zen 5 mobile = 256-bit), measured per-µarch
  latency/throughput for FMA/VPERMD/VPSHUFB/VHADDPS/loads (Zen 2–5, Intel
  P/E, Apple Firestorm/Icestorm), shuffle/port economics, load-use
  latencies, denormal cycle counts, Zen 5 frequency behavior, and the
  vendor-manual layer (AMD/Intel/Arm width + gather + flag-toggle
  policy, strided-load gather-vs-shuffle numbers, unroll rules).
- **references/audio-dsp.md** — read for audio/real-time DSP kernels:
  planar-vs-interleaved layout (interleave late), denormal killing (MXCSR
  0x9fc0 once at setup vs CamillaDSP's per-block flush vs the no_denormals
  RAII guard, plus the Rust FP-environment UB tension), SIMD/FFT-friendly
  block sizing, RT-callback discipline (assert_no_alloc), and the cpal
  BufferSize::Fixed footgun.
