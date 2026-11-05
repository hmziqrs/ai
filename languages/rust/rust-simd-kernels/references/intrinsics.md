# Arch intrinsics, target_feature, and runtime dispatch (ladder rung 3)

For hand-written `core::arch` kernels, C-intrinsic ports, and the
`#[target_feature]` safety model. Rust-side facts verified 2026-09-28 by
compile tests on rustc 1.98.1 stable / 1.100–1.101 nightly and toolchain sweeps
1.72–1.98, then re-verified 2026-11-05 on 1.99.1 stable / 1.101.0 nightly. The full per-arch stable/nightly table with tracking issues
lives in references/stability-matrix.md.

## The safety model — versions matter, and people get them wrong

- **UB rule**: calling a `#[target_feature(enable = …)]` function on a CPU
  without the feature is undefined behavior. wasm32 is the *documented
  exception*: unsupported features cause a module-load validation failure, not
  UB (Rust reference).
- **Safe fns may carry `#[target_feature]` since Rust 1.86.0** (2025-04-03,
  PR #134090). This is commonly mis-dated to 1.87 — it isn't; the bracket was
  compile-tested (rejected on 1.78/1.85, accepted on 1.88/1.98.1).
- **Since 1.87.0**: "Most std::arch intrinsics that are unsafe only due to
  requiring target features to be enabled are now callable in safe code that
  has those features enabled" (RELEASES.md words it as intrinsics "which don't
  take pointer arguments"). The `safe_unaligned_simd` crate wraps the rest, and
  the safe-token layers are fearless_simd `kernel!`, pulp `simd_type!`, and
  `archmage` `#[arcane]` (0.9.30). Read "safe" as *memory-safe given enabled features* — inside a
  `#[target_feature]` fn, most compute intrinsics no longer need `unsafe {}`.
- Compile-time `cfg(target_feature = "…")` is always available, any version.

## The dispatch skeleton (x86_64)

```rust
// The kernel body is ONE generic implementation with #[inline(always)]
// helpers — the two attributes cannot combine on the same fn (see below),
// so keep them on separate functions:
#[inline(always)]
fn kernel_body<V: Vector>(a: &[f32], b: &[f32], out: &mut [f32]) {
    // ... shared vector code, monomorphized per V ...
}

// #[target_feature] appears ONLY at the instantiation entry points:
#[target_feature(enable = "avx2")]
unsafe fn kernel_avx2(a: &[f32], b: &[f32], out: &mut [f32]) {
    kernel_body::<Avx2>(a, b, out)
}

pub fn kernel(a: &[f32], b: &[f32], out: &mut [f32]) {
    if std::is_x86_feature_detected!("avx2") {
        unsafe { kernel_avx2(a, b, out) }
    } else {
        kernel_body::<Scalar>(a, b, out)
    }
}
```

Rules that make this hold up:

- **Detect once, cache the result.** `is_x86_feature_detected!` "is somewhat
  slow… beneficial to detect available features exactly once and then cache
  the results" (2025 survey) — a `OnceLock`/`AtomicU32`, or a crate that does
  it for you (pulp's `Arch`, fearless_simd's `Level`, rten-simd).
- **A call only inlines when the callee's features are a subset of the
  caller's.** Measured on 1.99.1, x86_64, opt-level 3: an AVX2 callee under an
  AVX-only or no-feature caller stays a real `callq` with 256-bit arguments spilled
  to the stack, and so does an intrinsic reached through an `#[inline(always)]`
  helper that lands in a no-feature caller. In the other direction everything folds
  to one `vaddps` inside an AVX2 fn: `a + b` through an `Add` impl, a plain helper,
  and an SSE2 callee. So `a + b` on SIMD types must sit under a `#[target_feature]`
  entry point through `#[inline(always)]` or `#[target_feature]` functions, "otherwise
  the code still compiles but performance plummets" (Shnatsel, 2026-06-19; the ideas
  shipped in fearless_simd v0.5). Plain helpers inline by heuristic at opt-level 1+
  and stay calls at 0; across crates a non-generic helper also needs `#[inline]` or
  LTO. `#[inline(always)]` cannot combine with `#[target_feature]` (hard error on
  1.99.1; the nightly `target_feature_inline_always` feature is gone on 1.101).
  kouteiheika: "any mistake (e.g. missing an annotation somewhere) you make will
  just have the compiler silently not inline the intrinsics, completely killing your
  performance, and you're completely on your own debugging it". The memchr `Vector`-trait pattern
  (references/portable-simd.md) is the ecosystem's answer: generic kernel +
  `#[inline(always)]` inside, `#[target_feature]` only at the instantiation
  entry.
- **macOS x86 AVX-512 caveat**: `is_x86_feature_detected!` can false-negative
  there; rten-simd re-checks via `sysctlbyname("hw.optional.avx512vl/…")`
  (cites golang/go#43089). Steal that if you dispatch AVX-512 on macOS x86.
- A good in-the-wild exemplar to imitate: jxl-oxide — runtime-dispatched
  `#[target_feature(enable = "avx2", enable = "fma")]` / NEON kernels picked
  via `is_x86_feature_detected!` / `is_aarch64_feature_detected!`.

## x86_64

- Baseline is `fxsr, sse, sse2` (verified). The whole `avx512*` family
  — target features *and* intrinsics — is **fully stable since Rust 1.89.0
  (Aug 2025)**; verified on stable 1.99.1 by compiling `_mm512_add_epi32` (F),
  `_mm512_madd52lo_epu64` (IFMA), and `_mm512_add_ph` (FP16).
- Still nightly: Intel AMX (`amx-tile`/`amx-int8`/… → #126622), AVX10.1/10.2
  (#138843), `apxf`, and the newer AMX variants (`amx-fp8`, `amx-movrs`,
  `amx-avx512`) that appear in rustc 1.98.1's target-feature list.
- Width policy in one line: prefer 256-bit on Intel; 512-bit pays on Zen 4
  (double-pumped but "still smoked" Intel), Zen 5 (native), and Ice Lake+
  Intel. Full history and the uops.info numbers:
  references/stability-matrix.md.
- AVX2 vs AVX-512 kernels often must differ structurally (multiply +
  horizontal-add vs convert + vertical-add) — plan for two bodies, not one
  parameterized one (ChillFish8, integer-compression library author).
- LLVM inserts `vzeroupper` when leaving ymm/zmm code, so AVX/SSE transitions need
  no manual work outside hand-written asm. Each crossing still costs, so keep wide
  paths self-contained.

## aarch64

- NEON is **baseline and mandatory** on all 64-bit ARM; NEON intrinsics stable
  since 1.59; `is_aarch64_feature_detected!` stable since 1.60 (macOS via
  `sysctlbyname("hw.optional.arm.FEAT_*")`, Linux via
  `getauxval(HWCAP/HWCAP2)`).
- **Feature-attribute stability ≠ intrinsics stability.** The `fp16`, `bf16`,
  `dotprod`, `i8mm`, `aes`, `crc`, `sha2`, `lse` target-feature *attributes*
  are stable — but `vdotq_s32` (dotprod) only became stable in **1.98.0**,
  `vaddq_f16` (fp16) in **1.94.0**, and `vmmlaq_s32` (i8mm) is still nightly
  (stdarch_neon_i8mm #117223). Check the intrinsic, not the feature.
- Arm's documentation is a known hazard (ack_complete, HN): there is no
  portable CPUID equivalent, Arm is "terrible at documenting which intrinsics
  require specific FEAT_* flags" — "execution details had to be reverse
  engineered for Apple M1, and there is nothing for Oryon".
- **SVE/SVE2**: the `sve`/`sve2` target-feature attributes are stable
  (verified clean 1.72→1.98) but the *intrinsics* are nightly
  (stdarch_aarch64_sve #145052). On stable, SVE is reachable only through
  autovectorization: "SVE works with autovectorization as well, even on
  stable. Unfortunately, excluding pure asm this is currently the only way to
  use SVE in Rust" (top-voted r/rust comment; confirmed on 1.99.1:
  `-C target-feature=+sve` emits z-register ops with no warning).
- **Prefetch gotchas** (all compile-tested):
  - `_mm_prefetch(p, _MM_HINT_T0/T1/T2/NTA/ET0)` is *declared* safe (stable
    since 1.27) and the CPU may ignore it — but calling it from ordinary safe
    code **does not compile**: it carries `#[target_feature(enable = "sse")]`,
    so the caller needs `unsafe {}` or its own `#[target_feature]` wrapper
    (E0133). "Safe" describes the declaration, not callability.
  - `core::intrinsics::prefetch` **no longer exists** (E0425 on nightly) — it
    was split into `prefetch_read_data` / `prefetch_write_data` /
    `prefetch_read_instruction` / `prefetch_write_instruction` (still nightly-only,
    `LOCALITY` is now a const generic; the renamed fns emit real `prfm`).
  - `core::arch::aarch64::_prefetch::<RW, LOCALITY>` exists on nightly behind
    `stdarch_aarch64_prefetch` (#117217). On **stable**, PRFM still needs
    inline asm: `core::arch::asm!("prfm pldl1keep, [{}]", in(reg) ptr)`, inside
    `unsafe`.
  - Guidance unchanged by the mechanics: hardware prefetchers cover linear
    scans; software prefetch earns its keep for *irregular but predictable*
    accesses (pointer chasing, hash-probe chains, indirection), and too much
    prefetching causes evictions.

## Apple AMX and SME — what "stable" doesn't cover

Apple's matrix coprocessor is outside core::arch and LLVM entirely (no `amx`
target feature for AArch64):

- **AMX verified reachable from plain unprivileged userspace**: the full
  corsix/amx test suite (23 instruction classes × 40 parameter values —
  LDX/LDY/LDZ, STX/STY/STZ, EXTR, MAC16, FMA/FMS 16/32/64, VECINT/VECFP,
  MATINT/MATFP, GENLUT) built with clang and **passed completely (exit=0)** on
  macOS 27 / M3 Max with no kernel opt-in. Access is hand-encoded `.inst` /
  inline asm. State ≈ 5 KB (8×64 B X + 8×64 B Y + 4 KB Z). Present A13→M4
  (M2 adds bf16; M3 adds ldx/ldy/matint modes; M4 relaxes some extrh/vecfp
  offset bits).
- **M4 did NOT replace AMX with SME2 — it added SME2 alongside AMX.**
  Third-party benchmark (eugenehp/amx-rs, M4 Pro VM): AMX at 1500 GFLOPS =
  92% of Accelerate's 1630 for 1024³ sgemm — vendor-run, not independently
  reproduced. Crates: `amx-sys`/`amx-rs` 0.0.3 (2026-03-21) — no crate named
  `amx` exists (yvt/amx-rs was never published).
- **SME on M4 is a streaming-mode reality**: M4 CPU cores have no regular SVE
  — SVE exists only in streaming (SSVE) mode entered via `smstart`/`smstop`;
  one SME coprocessor per CPU cluster (all cores contend; data moves via
  shared L2). The University of Jena team upstreamed SME codegen into LIBXSMM
  JIT (1755 GFLOPS on 512×512 FP32 GEMM, M4 — their number). This M3 Max
  reports `FEAT_SME: 0` via sysctl; SME code was compile-verified only there.
- **Rust's SME reach** (measured on nightly 1.101.0 / LLVM 23.1.1):
  `sme/sme2/sme2p1/sme-f64f64/…` are listed target features;
  `-C target-feature=+sme` compiles with only a warning today (hard error
  coming per rust#162235); `core::arch::asm!("smstart sm")` compiles;
  `#[target_feature(enable = "sme2")]` needs
  `#![feature(aarch64_unstable_target_feature)]` (#150244); **no SME
  intrinsics exist in core::arch at all**. The official 2026 Rust goal lands
  SVE intrinsics first; for SME it says only "Begin design work"
  (rust-lang/rust-project-goals#270, open).
- If the job is BLAS-shaped on Apple Silicon, prefer Accelerate (AMX-backed)
  via bindings — see rust-simd-crates' numeric reference — over hand-rolling
  AMX.

## Porting C intrinsics

The cost model is one implementation per platform × per instruction set —
"That's a lot of code!" (2025 survey), with real-world pain examples:
safe_arch (multiversioning clash), zune-jpeg's `unsafe_utils_avx2.rs`,
jxl-rs's arcane macros. Port strategy that survives:

1. Keep the C source as the oracle: port one intrinsic cluster at a time and
   parity-test vector-by-vector against C output (or its spec vectors).
2. Map C flags to permissions, not behavior: `#pragma`-level contraction and
   `-ffast-math` effects do **not** transfer — rustc does no implicit FMA
   contraction, so opt in with `mul_add` or `algebraic_*`
   (references/autovectorization.md). `_MM_FROUND_*` arguments carry over as
   const generics.
3. Replace `cpuid`-style guards with `is_x86_feature_detected!` (or
   `is_aarch64_feature_detected!`) and the cache-once pattern; on aarch64,
   confirm each intrinsic's own stability before porting it.
4. Structure as the memchr `Vector`-trait pattern or adopt fearless_simd's
   `kernel!` / pulp's `simd_type!` machinery rather than inventing a
   macro layer — jxl-rs's "arcane macros" are what hand-rolled layers decay
   into.
5. If the C is NASM/MASM assembly rather than intrinsics (rav1e's case), the
   honest options are `cc`-build the asm or rewrite as intrinsics. Inline `asm!` is
   a black box to the optimizer and, per the 2026 survey, "isn't profitable if you
   just want to use an instruction or two".

Before porting at all, check whether autovectorized Rust already ties the C
(references/autovectorization.md's calibration set). Careful pure Rust can tie
scalar C for byte-oriented formats: lz4_flex's non-default unsafe build matches or
beats C lz4 in its vendor benches, and `lz4.c` itself contains no SIMD intrinsics.

## The instruction-family map — what exists, per arch

Before hand-writing anything from an exotic family, check whether a crate
already wraps it (rust-simd-crates' tables; memchr, crc32fast, RustCrypto,
xxhash-rust own most of these). The families that matter, with their
per-arch names:

| Family (job) | x86_64 | aarch64 NEON | wasm v128 | Used by |
|---|---|---|---|---|
| Table lookup (u8 classify) | `pshufb`/`vpshufb` `_mm_shuffle_epi8` | `tbl`/`tbx` `vqtbl1q_u8` | `i8x16.swizzle` | memchr, simd-json, httparse |
| Lane permute (arbitrary) | `vpermd`/`vpermilps`/`vpermps` | `zip/uzp/trn`, `ext` | `i8x16.shuffle` (two inputs, constant indices) | parsers, codecs |
| Compare → bitmask | `vmovmskps` `_mm256_movemask_ps` | `movemask` pattern (shift+add or `shrn` chains) — the two canonical NEON substitution sequences are in the notes below | `i8x16.bitmask` | string search, JSON classification |
| Blend/select per lane | `vpblendd`/`vblendvps` | `bsl`/`bit` | `v128.bitselect` | branchless kernels |
| FMA | `vfmadd` (`f32::mul_add` or `algebraic_*` from safe code) | `fmla` (`fcmla` exists for complex; rustfft 6.4.1 still builds complex multiply from `trn`+`fmla`) | `f32x4.relaxed_madd` (relaxed-simd) | everything numeric |
| Integer dot products | VNNI `vpdpbusd` (AVX-VNNI/AVX-512) | `udot`/`sdot` (dotprod), `smmla` (i8mm, nightly) | `i32x4.dot_i16x8_s` | ML quant kernels (rten) |
| Horizontal reduce | tree of `hadd`-avoid → extract+add | integer `addv` (one instruction); float `vaddvq_f32` is two `faddp` (measured, 1.99.1) | `i32x4.extadd_pairwise` etc. | every reduction (do it once) |
| Gather/scatter | `vgatherdps` — the survey reports autovectorized AVX-512 scatter/gather at 1.75–4× slower; restructure instead | none (LD1 lanes) | none | avoid; fix layout |
| Saturating math | `packs`/`packus` + `adds`/`subs` | `qadd`/`sqrdmulh` family | `i16x8.add_sat` etc. | audio, image (zune) |
| Widening/narrowing | `cvtepu8_epi16` + `pack` round-trips | `uxtl/sxtl` + `xtn` | `i16x8.extend_i8x16` + `narrow` | u8→u16 pipelines |
| AES | AES-NI `_mm_aesenc_si128` | `aese`+`aesmc` (aes feature, default on darwin) | none | RustCrypto aes 0.9 (runtime VAES-256/512) |
| Carryless mul (CRC, quote parity) | `pclmulqdq`/`vpclmulqdq` | `pmull` (aes feature) | none | crc32fast on x86, sonic-rs quote scan |
| CRC32 | SSE4.2 `_mm_crc32_u64` (CRC-32C polynomial only) | `crc32x` for IEEE, `crc32cx` for CRC-32C (crc feature, default on darwin) | none | crc32fast on aarch64; on x86 it uses carryless multiply because SSE4.2 lacks the IEEE polynomial |
| FP16/BF16 | `vcvtne2ps2bf16` (AVX-512 BF) | `f16` fma (fp16, default on darwin) | `f16x8` (FP16 proposal only) | ML, image HDR |
| String ops | `pcmpestri`/`pcmpistri` — **avoid**: slow, awkward semantics; classify via pshufb instead | none | none | legacy only |

Notes that change decisions:

- **`hadd`/horizontal ops are latency traps on x86** — reduce with a
  shuffle tree or extract-to-scalar instead; aarch64's integer `addv` is one
  instruction and fine. Measured floor: VHADDPS costs
  ≥1.5–2 cycles/instruction on *every* µarch swept (uops.info; Lion Cove's
  1.50 is the best anywhere) — and `hadd(same,same)` costs **2 shuffle µops
  where an extract-high + vertical-add tree costs 1** ("good for code-size
  but pretty much nothing else" — Peter Cordes,
  https://stackoverflow.com/a/49943540). **Never hsum inside a loop**:
  accumulate in multiple vertical accumulators, reduce once after
  (https://stackoverflow.com/a/35270026). For byte counting, `psadbw` is
  the widening 8→64-bit accumulate trick (widen without a full hsum).
- **One FP accumulator caps a reduction loop** (rule and references:
  references/autovectorization.md). Real-world confirmation: jsgroth's
  hand-written AVX2 dot product *lost* to the auto-vectorized `algebraic_add`
  version, even the 128-bit SSE one, because the intrinsics version had one
  accumulator on Zen 4 (https://jsgroth.dev/blog/posts/trying-to-make-a-loop-auto-vectorize/).
- **NEON has no PMOVMSKB — use the two canonical substitution sequences**
  (Geoff Langdale, "Fitting My Head Through The ARM Holes",
  https://branchfree.org/2019/04/01/fitting-my-head-through-the-arm-holes-or-two-sequences-to-substitute-for-the-missing-pmovmskb-instruction-on-arm-neon/):
  the shift-narrow (`shrn`-based, for i8→bit pairs) and the
  narrow-then-shift chains every aarch64 kernel author otherwise reinvents.
  This is the concrete fix for the portable-movemask hole
  (references/portable-simd.md) — burntsushi: "There's no optimal portable
  `movemask`… aarch64 NEON doesn't have it".
- **wasm's `i8x16.shuffle` takes two vectors and any constant 16-byte pattern**, and
  `i8x16.swizzle` is the runtime-indexed form. Relaxed-simd's
  `f32x4.relaxed_madd` and `i8x16.relaxed_laneselect` are the perf wins behind the
  dual-build pattern (the `release-flags.md` reference in rust-superopt).
- The crypto/CRC families are why "SIMD crate" and "SIMD kernel" blur:
  crc32fast and RustCrypto ARE the instruction families, wrapped.
- For separator/byte-class scanning in hand-written line parsers, prefer
  the **memchr crate over reimplementing**: it ships CPU-specialized
  implementations std lacks — the pattern behind m03r's ~1000× fail2ban
  speedup (https://habr.com/ru/articles/668634/).

## The vendor gather decision table (Intel ORM §15.16.4 + AMD SOG rec 8)

The instruction-family map above says "avoid; fix layout". This is the
vendors' own cut of *when* a gather is still right:

- **Prefer regular loads + shuffles when** the pattern is: sequential
  elements; fewer than 4 elements (SIMD load + horizontal moves); **small
  fixed strides** (load all nearby elements + `VPERMQ`/`VPERMI2d` to pick
  even/odd lanes); transpositions (loads + shuffle/permute/blend); redundant
  elements (gather once, then `VBROADCAST`/blend to build sibling vectors).
- **Prefer VGATHER for 4+ elements with unknown masks (conditional gathers) or a
  vectorized index calculation** (Example 15-44), and then:
  use the **dword-index form** (qword indices waste half the register slots
  without latency gain); **hoist it well ahead of consumers** (it is
  long-latency); **pre-zero the destination with VXOR** first — VGATHER
  merges unmasked elements into the old destination, creating a false
  dependency on the register's previous value. Wider gathers amortize
  better: 256-bit VGATHER latency is less than 2× the 128-bit form.
- AMD's matching policy (Zen 5 SOG §2.11.2 rec 8): "Avoid GATHER
  instructions when the indices are known ahead of time. Vector loads
  followed by shuffles result in a higher load bandwidth." Measured scale of
  the gap (Krzikalla, CppCon 2024): shuffle-built stride-2 loads run 2–10×
  the GB/s of the explicit gather intrinsic —
  references/hardware-costs.md.
- **G2S (gather-to-shuffle)** is the compiler-side version of the same
  idea: Intel ORM §17.22 replaces `vpgatherdd` with 4× `vmovups` +
  `vpermi2d` for strided AOS→SOA — the shape to imitate when porting such a
  loop by hand.

Sources: Intel 64/IA-32 ORM Vol 1, 248966-051US §15.16.4/§17.22
(https://cdrdv2.intel.com/v1/dl/getContent/671488); AMD Zen 5 SOG PUB 58455
(https://docs.amd.com/v/u/en-US/58455_1.00).

## Compress / left-pack & movemask-inverse cookbook

Filtering elements by mask (left-packing) has four canonical recipes — pick
by ISA and µarch (all from the answers on Stack Overflow question 36932240: Peter
Cordes, Froglegs, Z boson, Denis Yaroshevskiy). Yaroshevskiy's
"Advanced SIMD Algorithms in Pictures" deck names the same four families —
hardware compress, tiny LUT, BMI2 bit tricks, switch+shuffle — plus a hybrid
SIMD/scalar fallback, and adds the derived idioms: **memcmp = find_if + zip
with `first_true` as any_of + reduce_min_index**, and single-register sorts
via bitonic sorting networks; vectorized-sort lineage: Bramas arXiv:1704.08579,
vqsort arXiv:2205.05982, Intel x86-simd-sort.
https://denisyaroshevskiy.github.io/presentations/dyaroshev_presentations/conference_talks/advanced_simd_algorithms_in_pictures.html

1. **AVX2 + BMI2**: `pext` a packed self-index constant
   (`0b111'110'100'…'000`) against the mask, `pdep` the resulting indices
   into `0x0101010101010101` (dword) → multiply by 0xFF → `vpermps`/`vpermd`
   lane-crossing shuffle. Byte-granular masks: pdep constant
   `0x0F0F0F0F0F0F0F0F` and `expanded_mask |= expanded_mask << 4` instead of
   the ×0xFF multiply. **Trap: pdep/pext are ~6 µops / 18-cycle latency on
   Zen 1–2** (fine from Zen 3) — on pre-Zen3 AMD use Froglegs'
   broadcast+`vpsrlv` LUT instead ("a compressed LUT, which is 768(+1
   padding) bytes, instead of 8k" — one scalar broadcast, shifted per
   lane, then masked to the lower 3 bits; vpermd consumes only bits
   [2:0] of each index dword per the Intel SDM,
   https://www.felixcloutier.com/x86/vpermd:vpermw).
   For f64 there is no register-controlled VPERMPD — you still drive
   VPERMPS. https://stackoverflow.com/a/36951611 (+ /a/36949578)
2. **SSE2 fallback**: an instruction LUT — a switch of shufps immediates;
   "five of the sixteen cases don't need to modify the vector"
   (https://stackoverflow.com/a/36965322). 256-bit sub-dword types split
   into two 128-bit `pshufb` compresses (Denis Yaroshevskiy's production
   `std::remove`, https://stackoverflow.com/a/61431303).
3. **AVX-512**: `vpcompressps/vpcompressd` exists for exactly this
   (dword/qword until VBMI2 in Ice Lake/Zen 4) — but **compress to a
   register + one full overlapping unaligned store**, advancing the output
   pointer by `popcnt` of the mask; **compress to a memory operand is
   "disastrously slow on Zen 4"** (uops.info measurement).
   https://stackoverflow.com/a/36949618
4. **Movemask inverse** (bitmap → vector of 0/1): per-element-count decision
   table LUT vs ALU; `_mm_min_epu8(v, set1(1))` turns 0xFF masks into 0/1
   without a cmpeq; on AVX-512 prefer `kmovw` + "scalar popcnt on the mask
   results" (https://stackoverflow.com/a/36491672).

## Mask → index compaction (bits to indexes)

Turning a movemask into lane indices — the idiom inside memchr/aho-corasick
interiors: BMI2 PDEP/PEXT tricks for index computation, and AVX-512
`vpcompressd` to compact matching elements directly (Langdale, "Bits to
indexes in BMI2 and AVX-512",
https://branchfree.org/2018/05/22/bits-to-indexes-in-bmi2-and-avx-512/).
Pair with `trailing_zeros()`/TZCNT on the mask to iterate set bits
branchlessly — the shape of every "find all matches" kernel.

## The x86 integer-multiply ladder (no single vmulq for all widths)

From mod_poppo's GHC-NCG SIMD implementation notes (a language-backend
author's hard-won ladder; https://zenn.dev/mod_poppo/articles/simd-implementation):

- `int8x16`: interleave into 16-bit lanes, multiply, recombine.
- `int32x4`: two `pmuludq` partial products, or SSE4.1 `pmulld`.
- `int64x2`: **three `pmuludq` partial products**, or AVX-512DQ `vpmullq`.
- FP negation/abs have no dedicated x86 instructions — always XOR/AND sign
  masks. The 32 AVX comparison predicates decompose as 4 relations
  (=,<,>,unordered) × signaling/non-signaling. And **the Intel Intrinsics
  Guide is incomplete** (e.g. `_mm_range_ss` missing) — cross-check against
  LLVM's headers when an intrinsic "doesn't exist".

## Field-proven kernel patterns

Small, sourced patterns that have won in production or competitive settings:

- **SIMD alias-table/CDF lookup** (benchmarks-game fasta-rust-7):
  broadcast the needle (`_mm_set1_epi32`), compare against the cumulative-
  probability vectors (`_mm_cmplt_epi32`), count survivors by subtracting
  the comparison masks from a zero vector (0 − (−1) = 1 — no cmpeq-to-bool
  needed), horizontal-sum via `_mm_extract_epi32`; `#[cfg(target_feature =
  "sse2")]` with a scalar fallback loop.
  https://salsa.debian.org/benchmarksgame-team/benchmarksgame/-/blob/master/public/program/fasta-rust-7.html
- **Permutation as a u128 of nibbles** (fannkuchredux-rust-6): store a
  16-element permutation in a u128; reverse/rotate with one
  `_mm_shuffle_epi8` looking up precomputed 16-entry u128 mask tables;
  index bytes with `_mm_extract_epi8`. One pshufb replaces a whole
  reversal loop. (Same source tree, fannkuchredux-rust-6.)
- **Branchless membership via sign bit + popcnt** (yua134's 260B-trials
  Monte-Carlo, ~18B trials/s): test x²+y²−1 ≤ 0 by reading the sign bit and
  counting with popcnt — no compare/branch. Same article's float
  conversion: set the exponent field to 127 → value in [1,2), subtract 1 —
  no division. https://zenn.dev/yua134/articles/montecarlo-pi
- **Autovec-bait struct** (benchmarks-game mandelbrot-rust-4):
  `#[repr(align(32))] struct F64x8([f64; 8])` with `splat()` and
  macro-generated Add/Sub/Mul over the lane array — zero intrinsics, LLVM
  vectorizes the fixed-size array ops. A rung-1 shape that often beats
  jumping to rung 3.
- **Six canonical AVX2/FMA rolling-indicator kernel shapes** (0xItsss/
  Quince): `sum`, `weighted_sum`, `sum_and_sum_xy`, `sum_abs_diff`,
  `min_max`, `sum_sq_diff` — before inventing a kernel shape, check these;
  and define the scalar tail + numerical contract for each.
  https://habr.com/ru/articles/1064622/

## Production war-story kernels

Patterns with production measurements behind them (all `[vendor]`: vendor- or
author-reported, not reproduced; sources inline). Each upgrades or extends a pattern already in
this file.

### Branchless multi-way lookup: offset tables over distinct-byte remapping

When a hot path asks "which of N known byte sequences does this window
match?" and the table fits in L2/L3, replace hash lookups (and even
Aho-Corasick) with **offset tables indexed by remapped distinct bytes**:
compress the alphabet to its distinct bytes, then let each byte offset into
a table of per-position candidate ranges — no branches, no hashing, no
cache-line scatter. Cloudflare's WAF ML preprocessing went HashMap →
Aho-Corasick (1.44–1.71×) → plain `match` on 3-byte ngrams (rustc emits a
jump table, 1.94–2.20×) → branchless offset tables (~500 KiB total, L2/L3-
resident, 5.66–12.09×), part of a 1519 → 275 µs (−82%) end-to-end win at
9.5M req/s. Sizing rule: the table must sit in cache — that is the whole
space-for-latency trade.
Source: https://blog.cloudflare.com/making-waf-ai-models-go-brr

### Token-position bitmaps: classify two classes over 128 B, walk with TZCNT

For delimiters/token boundaries, change the program from latency-bound to
**throughput-oriented**: instead of finding the next token, build bitmaps of
ALL token positions in a 128-byte window — two token classes at once (e.g.
name/value delimiter AND newline) via range-check compares + PMOVMSKB, then
walk the masks with TZCNT. Cloudflare's PicoHTTPParser AVX2 work measured
1.68–1.79× over an SSE4.2 PCMPESTRI approach on two HTTP benchmarks (Haswell
i5-4278U). A first AVX2 port that still searched token by token gained nothing,
because HTTP fields are short; the win came from the changed program shape. Pairs
with the mask→index compaction section above.
Source: https://blog.cloudflare.com/improving-picohttpparser-further-with-avx2/

### NEON nibble-split classification + prefix-XOR parity (one carryless multiply)

Byte-classification on aarch64: split each byte into high/low nibbles, look
each up in a 16-entry table via `vqtbl1q_u8`, AND the results → class
bitmaps (Geoff Langdale's technique, now shown end-to-end in Rust). Compress
to one `u64` bitmask per 64 bytes; quote-parity (inside/outside a quoted
field, where escaped `""` pairs cancel) is a **prefix-XOR over the quote
bitmask — a single `vmull_p64` carryless multiply**, or a 6-op shift-XOR
chain. Between chunks, toggle branchlessly: `carry ^= (quotes.count_ones()
& 1) != 0`. Extract boundaries with `leading_zeros()`. A technique post
(no published numbers) — but the shapes are verified Rust
(`std::arch::aarch64`) and compose with the PMOVMSKB-substitution sequences
above.
Source: https://chunkofcoal.com/posts/simd-csv/

### AVX-512 compress-store for index output (range filters)

Outputting the sorted list of indexes where a predicate holds — the range-
filter primitive feeding columnar search: compare each lane against the range to
get a 16-bit mask, then `_mm512_mask_compressstoreu_epi32` emits exactly the matching
indexes with no branches. Measured 8.6 **billion** u32/s at 50% selectivity
vs 170M/s for un-vectorized scalar and ~300M/s for the best branchless
scalar — always write `output[output_len] = id as u32;` and advance with
`output_len += if range.contains(&el) { 1 } else { 0 };`, truncating
afterwards (Skylake 8124, author-measured). Two caveats still apply:
**compress-to-memory is measurably slow on Zen 4** (compress to register +
overlapping store there, per this file's cookbook), and rustc does **not**
autovectorize `iter().enumerate().filter().map()` chains into this shape (measured
on 1.99.1 with `target-cpu=znver4`: no `vpcompress`, no zmm) — it is a hand-kernel.
Source: https://quickwit.io/blog/simd-range

### Fixed-size branchless binary search: `&[u32; N]` + `(start, len)`

Sorted-block search (tantivy's `seek` was 73.6% of intersection-query
time): type the parameter as a fixed-size array reference — `&[u32; 128]`,
not a slice — and track `(start, len)` instead of a `Range`. LLVM unrolls
to exactly log2(N)=7 comparisons, removes all bounds checks, and emits
CMOVs (+ `setb`/`shl` for the first iteration, `adc` for the last): ~9.55
cycles estimated by a CPU simulator vs 26.29 for an SSE2 linear search; seek
microbench −35% at p90 but +11% at p1, AND queries 10% faster end-to-end. The
author's std complaint has aged: `binary_search` went branchy in Rust 1.25
(#53823), but PR #128254 rewrote it in 2024, and on 1.99.1 a `[u32; 128]`
`binary_search` compiles to 6 `cmov` and no conditional jumps (x86_64, measured), so
try std first. Codegen quality is still not stable across rustc versions: tantivy
ships a `get_unchecked` variant, and an equivalent `Range`-based loop got none of the
optimizations. Same class as the
"autovec-bait struct" pattern above: shape the types for the compiler.
Source: https://quickwit.io/blog/search-a-sorted-block

### RustFFT's kernel-shape rules (ejmahler, author-reported)

The design write-up behind RustFFT 5.0's AVX code (5–10× over 4.0, matching
or beating FFTW at every tested size — author-reported benchmarks):

- **Three causes of SIMD slowdown**, in the author's own order: (1) swapping
  data within a SIMD register, (2) loading/storing the same data more than
  once, (3) needing more than ~10–15 live chunks of memory. Structure the
  algorithm to minimize all three before touching intrinsics.
- **The winning shape**: monomorphize the column radix B to a compile-time
  constant, load one vector register per row, run B FFTs across the columns.
  B=12 is the sweet spot on AVX2 — **12 of 16 registers for data + 4 for
  temporaries, "just barely enough"**; **radix-16 spills to memory and
  loses**. On AVX-512, 32 vector registers meet only 16
  general-purpose registers for array pointers — B>16 is unreachable
  regardless of vector width.
- **40–50% of FFT time is the transpose** — unavoidable in the six-step
  decomposition, which is otherwise cache-friendly but "just about the worst
  possible architecture for SIMD" (3 of 6 steps are transposes). Merging the
  twiddle multiply into the column FFT removes a store/load round-trip.
- Vectorizing only the twiddle-multiply step "barely changed" performance —
  too small a fraction of runtime and only 3–4 registers used. Lesson:
  restructure for register-budget coverage of the *dominant* step, not the
  easiest one.

Source: https://users.rust-lang.org/t/exploring-rustffts-simd-architecture/53780 ;
RustFFT 5.0 announcement: https://users.rust-lang.org/t/rustfft-5-0-0-experimental-1-now-faster-than-fftw/53049

## Cost numbers

Cost numbers for every instruction family above: references/hardware-costs.md
(per-µarch measured latency/throughput, port economics, load-use latencies).
