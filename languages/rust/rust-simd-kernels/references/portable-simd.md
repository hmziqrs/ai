# Portable SIMD layers — pick and use (ladder rung 2)

Covers the explicit-vector crates on stable, `core::simd` on nightly, the
`multiversion` crate, and the hand-rolled dispatch pattern the ecosystem
converged on. Survey provenance: Shnatsel's "The state of SIMD in Rust" 2025
article and 2026 follow-up (2026-09-25,
shnatsel.github.io/state-of-simd-rust-2026/), the r/rust thread, HN threads, and
crate source reviews. Versions and download counts are crates.io data as of
2026-11-05; both surveys, the HN quotes, and the crate sources were re-checked then.
r/rust quotes could not be re-fetched and are reported only.

## The stable landscape

| Crate | Version (date) | Dispatch model | DLs | The load-bearing facts |
|---|---|---|---|---|
| `wide` | 1.7.1 (2026-09-14) | **build-time only** — README: runtime detection or crates like multiversion "do not work with `wide`"; x86 defaults SSE2, wasm needs `+simd128` | 91.91M | "Near drop-in replacement for std::simd"; explicit MSRV policy (1.89); depends on safe_arch on x86 and bytemuck. **Fundamentally incompatible with multiversioning** — work around lack of generics with `macro_rules!`. `sin_cos` is real SIMD polynomial code (ported from Agner Fog's vector class library, per source); its precision is "explicitly left unspecified". |
| `pulp` | 0.22.3 (2026-06-20) | **runtime** — `Arch::new().dispatch(...)`, `WithSimd` trait, `with_simd!` macro (pulp-macro dep) | 35.94M | Powers **faer** (faer pins pulp 0.22.2 with `x86-v3` default; `x86-v4` only inside faer's `nightly` feature; rayon optional but on by default). Safe abstraction over core::arch; **native SIMD width only** (kernels must handle variable-width chunks); f32+f64 means duplication; mostly math ops (no swizzles). Dispatches to AVX2/AVX-512/NEON/WASM; SSE2/SSE4 code exists (`src/x86/v1.rs`, `v2.rs`) but needs custom dispatch to opt in (2026 survey); fixed-width vectors "technically possible, but completely undocumented and quite awkward"; **sparsely documented** (don't quote a docs-coverage number); most verbose multiversioning. Enables safe non-level intrinsics (e.g. `_mm_aesenc_si128`) via `simd_type!` — "the best (and only) way to do it safely without rolling your own SIMD feature tokens". Put the whole hot loop in `isa.vectorize(#[inline(always)] \|\| ...)`: calling those intrinsics outside it works, but "performance is awful". Maturity datapoint: Shnatsel contributed fixes including a soundness bug while researching. |
| `fearless_simd` | 1.2.0 (2026-10-25; 1.0.0 was 2026-09-21) | one-time `Level` token + optional `#[simd]` macro; internals below | 13.72M | Linebender (repo linebender/fearless_simd; top contributors Shnatsel, raphlinus, LaurenzV); MSRV 1.89, edition 2024, zero-dependency core (`libm` optional). "All-in-one": multiversioning built in; orders of magnitude less unsafe. Gaps: explicit `simd: S` boilerplate, no trigonometry, no early AVX-512 or NEON extension levels. **COI caveat below.** |
| `rten-simd` | 0.27.0 (2026-10-02) | runtime, trait-based | 2.15M | From the RTen ML runtime; "inspired by Google's Highway and the pulp crate"; **manual multiversioning on stable Rust** — a `SimdOp { fn eval<I: Isa> }` trait with `#[target_feature]` inner fns; dispatch ladder aarch64-NEON → x86_64 AVX-512(f/vl/bw/dq+f16c) → AVX2(+fma,f16c) → wasm simd128 → generic; MSRV 1.94. Notable: re-checks AVX-512 on macOS via `sysctlbyname("hw.optional.avx512vl/…")` because `is_x86_feature_detected!` can false-negative there (cites golang/go#43089). |
| `archmage` (+`archmage-macros`, `magetypes`) | 0.9.30 (2026-10-25) | CPU-tier tokens + `incant!` | 0.44M | imazen. "Archmage lets you write SIMD code in Rust **without `unsafe`** — your crate can keep `#![forbid(unsafe_code)]` while calling intrinsics directly": pick a CPU tier, prove once with `summon()`, and the type system keeps every intrinsic call sound; x86-64/AArch64/WASM, `no_std + alloc`, MSRV 1.89; `#[magetypes(define(f32x8), v3, neon, wasm128, scalar)]`; intrinsics browser at https://imazen.github.io/archmage/intrinsics/. Adopted by **rav1d-safe** 0.6.0 ("Safe SIMD fork of rav1d"). **Trust tension**: the 2026 survey reviews archmage but excludes its `magetypes` sibling as AI-driven, so benchmark and read the kernels before adopting. https://github.com/imazen/archmage |
| `macerator` | 0.5.2 (2026-10-29) | runtime | 1.78M | Started as a pulp wrapper, now has its own backend (README). Adds element-type generics and some f16, x86 + WASM + NEON + LoongArch (LoongArch needs nightly); drops safe intrinsic access and most documentation. MSRV 1.94, and README now says AVX-512 works on stable, which supersedes the 2026 survey's "requires a nightly compiler". 11 reverse deps on crates.io (burn family, a burn fork, RUDA crates); the 2025 survey called it "oddly obscure and therefore unproven". |
| `vek` | 0.17.2 (2025-09-23) | **none, ever** | 1.30M | On stable, vek is `#[repr(C)]` structs with macro-generated per-lane scalar ops relying on autovectorization — no runtime detection, no core::arch intrinsics anywhere in src. Real SIMD only on nightly + non-default features (`repr_simd`, `platform_intrinsics`); non-power-of-two Vec3 is forced `#[repr(C)]`. Treat as convenience 2D/3D math, **not** a SIMD toolkit. |
| `simdeez` | 3.0.1 (2026-03-25) | runtime + compile-time | 0.31M | **Do not recommend.** The 2026 survey excludes `magetypes`, `simdeez`, and `thermite` as "primarily AI-driven" and calls the latter two "disconcertingly buggy"; real correctness bug arduano/simdeez#131 ("Tests check for ULP<=35, not ULP<=3.5", open since 2026-08-31); README admits only i32/i64/f32/f64 are "well fleshed out". It also excludes `jxl_simd`/`pathfinder_simd` ("not intended for a general audience"). Note that crates.io lists `magetypes` in the same repo as `archmage`, which the survey does review. |

The "fancy iterators" approach is dead: the one crate taking it (`faster`) has
been abandoned since 0.5.2 (2021-03-25).

## The fearless_simd COI caveat — do not skip

The 2026 survey (2026-09-25) presents fearless_simd as the all-in-one answer, and
its author states in the opening paragraph that he is now a fearless_simd
maintainer. To offset that he invited the authors of std::simd, wide, pulp, and
macerator to review a draft, but kept editorial control. **Do not present
fearless_simd's superiority as settled fact; present it as a strong option and let
the user's benchmark decide.** Evidence from outside the survey:

- **memchr-n** (Dr-Emann, BurntSushi/memchr#241): built on fearless_simd; "In my
  benchmarks, memchr-n tends to nearly always beat memchr" (its author's numbers,
  M1 Pro).
- **PhastFT** 0.4.1: README lists "No `unsafe` code" and SIMD on SSE4.2/AVX2/NEON/
  WASM through fearless_simd; power-of-two sizes only.

## fearless_simd internals (what you are adopting)

From source review:

- `Level` is a non-exhaustive enum of **zero-sized capability tokens**.
  `Level::new()` detects once on x86 — an Ice-Lake AVX-512 test that is a
  32-feature conjunction sourced from `rustc --print=cfg -C
  target-cpu=icelake-server`, then x86-64-v3, v2, SSE2+fxsr, fallback —
  cached in an `Aligned128<LazyLock>`. Non-x86 targets do no runtime detection.
- The variants: `Sse2`, `Sse4_2`, `Avx2`, and **one** Ice Lake-class `Avx512`, so
  early AVX-512 CPUs take the AVX2 path; `Neon` on aarch64 with no extension levels;
  `WasmSimd128`; `Fallback` only where no SIMD baseline exists or under
  `force_support_fallback`. (A two-tier AVX-512 ladder, NEON extension levels, and a
  32-bit scalar fallback describe `archmage` in the 2026 survey, not this crate.)
- `dispatch!(level, simd => expr)` monomorphizes the expression per compiled
  level, with binary-size opt-outs (`--cfg disable_dispatch_sse2|sse4_2|
  avx2|avx512`).
- Audited unsafe surface: `assume_supported()` const fns carrying
  `#[target_feature]`; a `kernel!` macro that makes raw intrinsics safe inside
  a wrapped safe fn (it rejects `unsafe fn` bodies); an internal bytemuck-style
  `SimdPod` transmute layer.
- **Its multiversioning "is controlled by whoever builds the final binary"** —
  an end-user-build-flags property that matters for library authors (the
  inverse of sonic-rs's build-flag gotcha).

## The `multiversion` crate (0.9.2)

Syntax — **compile-tested on 0.9.2** (edition 2024, aarch64 and x86_64), and the old
positional form no longer compiles (it was 0.7-era):

```rust
#[multiversion::multiversion(targets("x86_64+avx+avx2"))]
fn kernel(a: &[f32], b: &[f32]) -> Vec<f32> { /* ... */ }

// or let the crate pick the target list:
#[multiversion::multiversion(targets = "simd")]
fn kernel2(a: &[f32]) -> f32 { /* ... */ }
```

Facts that shape usage:

- **Detection runs once; dispatch runs on every call.** The 0.9.2 docs: features
  are detected on first invocation and cached in a static atomic. Each call still
  pays "a little bit of overhead… under a dozen instructions" (2026 survey). No
  `self`/`Self`/`impl Trait` returns.
- The 2026 survey's rule of thumb, verbatim: **"if your function has a loop in
  it, add #[multiversion]; if it processes a handful of values add
  #[inline(always)], so long as there is #[multiversion] somewhere up the call
  chain."** Keep the multiversioned function coarse-grained (loops, not leaf
  ops).
- **AVX-512 gating changed after the survey.** The survey says multiversion only
  checks that AVX-512 is present; the 0.9.2 docs say runtime selection requires Ice
  Lake's extensions, overridable with `RUSTFLAGS="--cfg
  multiversion_allow_slow_avx512"`.
- It is the only crate that lets you list exact CPU extensions rather than a
  predefined level (survey). The survey's wishlist also says iterators still
  conflict with multiversioning, so check the asm when a body leans on adapters.
- `multiversion` "works great with autovectorization" (2025 survey) — the
  attribute supplies the ISA permission, LLVM does the vectorizing.
- **cargo-multivers** (whole-binary multiversioning) "only works for
  long-running programs, otherwise its startup costs dwarf" the SIMD gains — not a
  general answer.

## The memchr pattern — hand-rolled dispatch done right

What ripgrep/memchr actually does (burntsushi, HN), when you want rung 2/3
without a crate:

```rust
// One kernel body, generic over the vector type:
trait Vector: Copy {
    unsafe fn splat(byte: u8) -> Self;
    unsafe fn load_unaligned(ptr: *const u8) -> Self;
    unsafe fn cmp_eq(self, other: Self) -> Self;   // -> mask
    unsafe fn movemask(self) -> u64;               // arch-specific
    // ...
}

// Every helper is #[inline(always)]...
#[inline(always)]
fn memchr_generic<V: Vector>(haystack: &[u8], byte: u8) -> Option<usize> {
    // ... one implementation ...
}

// ...and #[target_feature(enable = ...)] appears ONLY at the instantiation
// entry points, one per ISA:
#[target_feature(enable = "avx2")]
unsafe fn memchr_avx2(h: &[u8], b: u8) -> Option<usize> { memchr_generic::<__m256i>(h, b) }
```

- burntsushi: "ripgrep wouldn't be as fast as it was if it weren't possible to
  use SIMD on stable Rust".
- **The portable-movemask hole is real**: "There's no optimal portable
  `movemask`… aarch64 NEON doesn't have it" — byte-masking idioms need a
  per-arch strategy.

**The strongest anti-hand-SIMD case on record** — kouteiheika's six-point
rebuttal to this pattern (HN, 2025-11-06):

1. You must design around it; you can't make an existing generic function use SIMD.
2. `#[inline(always)]` can't be used with `#[target_feature]`.
3. You need `#[inline(always)]` on your whole call stack.
4. You have to sprinkle `unsafe` everywhere.
5. You must manually ensure you aren't calling something you shouldn't, which
   `#[target_feature]` would otherwise prevent.
6. "any mistake (e.g. missing an annotation somewhere) you make will just have the
   compiler silently not inline the intrinsics, completely killing your
   performance, and you're completely on your own debugging it".

Corroborating maintenance cost (Shnatsel, reported from the r/rust thread): "an FFT
library that has 3 algorithms for 5 instruction sets and 2 types… added up to 30
mostly handwritten implementations. And I gave up trying to optimize that." And
the mechanics from his 2026-06-19 article "Safe SIMD in Rust, even on the inside":
`a + b` on SIMD types needs a caller with `#[inline(always)]` or `#[target_feature]`,
"otherwise the code still compiles but performance plummets" (measured subset rule:
references/intrinsics.md).

## What portable layers give you that autovec doesn't

raphlinus (Linebender/fearless_simd author): "There is a big gap between just
autovectorization and the portable primitives a library like Highway or
Fearless SIMD will give you. For example, I haven't seen autovectorization do
select or swizzle." Also from that thread: fearless_simd's "downcasting" is
microarchitecture specialization; "The day of 'fire and forget' portable SIMD
has not yet arrived"; "you do have to measure… I frequently look at the
assembler output". Counterweight (simonask): "Auto-vectorization is actually
quite fragile in 2026" — the reason rung 2 exists at all.

Structural note from a practitioner (ChillFish8, integer-compression
library): AVX2 vs AVX-512 kernels often must differ *structurally*
(multiply+horizontal-add vs convert+vertical-add), so per-ISA bodies are
sometimes unavoidable even inside a portable layer.

## `core::simd` / `portable_simd` — the nightly section

- **Nightly-only, #86656, `needs-rfc`, no date.** Supports all instruction
  sets LLVM supports; vendor lowerings exist for x86/x86_64, aarch64/arm64ec,
  armv7-NEON, wasm32, powerpc(64), loongarch64, hexagon — **not RISC-V**
  (scalar fallback there).
- **The actual 2026 blocker chain** (calebzulawski, portable-simd#364,
  2026-08-04, https://github.com/rust-lang/portable-simd/issues/364 —
  supersedes the 2023 "lane counts + masks + swizzles" trio):
  "The thing we are waiting on right now are two major structural changes
  to the API. One is **#493** which separates the scalar type from the
  length… The other is **#483** which changes masks to use the scalar type
  as the generic parameter rather than an integer. We probably want to
  finish up #493 first and then rewrite #483."
  (https://github.com/rust-lang/portable-simd/issues/493 ,
  https://github.com/rust-lang/portable-simd/issues/483 .)
  A subset-stabilization proposal (hsivonen, same thread) drew that reply, and both
  PRs were still open on 2026-11-05. Do not teach a date or an ETA.
- **The swizzle_dyn trap** (Shnatsel, 2026-06-20,
  https://shnatsel.github.io/improving-std-simd-swizzle-dyn/): the
  swizzle_dyn fast path "is selected during build-time of the standard
  library", so good performance requires `-Zbuild-std` **plus** target-cpu
  RUSTFLAGS that crash on older CPUs — and **runtime multiversioning cannot
  fix it**.
- `Simd<T, N>` for N = 1..=64 (aliases up to 512-bit); f16/f32/f64/i*/u*
  elements; masks with arch-specific layout.
- **Expect API movement**: the 2026 survey says it "still undergoes infrequent
  breaking API changes"; exDM69 calls the API "relatively stable". Paths bite: `use
  std::simd::SimdFloat` does not resolve because the trait lives at
  `std::simd::num::SimdFloat`; that path and `std::simd::prelude::*` both compile on
  1.101.0-nightly (2026-10-31). Separately, the trait is `pub impl(self)`, so
  downstream code can't implement it. Pin a nightly.
- **Naming hazard**: the historical crate name `packed_simd2` does not exist on
  crates.io. The rust-lang project's crate publishes as **`packed_simd_2`**, frozen at
  0.3.8 since 2022-06-01, so old blog posts citing `packed_simd2` point at nothing.
  Redirect users to the crates above on stable.
- "Pairs well with the multiversion crate" (2025 survey) — the combination the
  old crate tables omitted.
- `reduce_sum()` is "the worst case for both performance and accuracy". Measured
  on an f32x8 sum-of-squares: the loop is `fmul.4s`+`fadd.4s`, while the final
  reduction is mostly scalar `fadd` (×6).
- `sin()` is scalar under the hood (4 `bl _sinf` for f32x4, measured) — the survey's
  "shipping scalar implementations in a SIMD guise is the cardinal sin".
- Trig: `sleef` is the best option ("only a little buggy"; sleef 0.3.3,
  2026-02-21, 39.8k DL) but third-party extensions don't compose: it doesn't work
  with `multiversion` unless you fork it.
- Production datapoints when the user can run nightly: Chromium uses
  std::simd in production on nightly "trying to avoid the least stable APIs"
  (mdriley); exDM69 reports ~4 years on nightly std::simd at "~20x my scalar
  code, 5x from just a naive translation", with f32x8 "faster than f32x4 even on
  128b hardware"; camel-cdr: "For Zen5 you probably want to use f32x32".

## Cross-language design precedents (Java / .NET / Go / ISPC)

Every ecosystem that solved this problem converged on the same answers
Rust's crate table encodes — use these as authority when the choice is
disputed:

- **Two levels, always**: arch-specific intrinsics + a shape-portable layer
  above. Go shipped exactly this under `GOEXPERIMENT=simd` (`simd/archsimd`
  AMD64 in Go 1.26, the portable size-agnostic `simd` package + ARM64/Wasm
  archsimd in Go 1.27 RC — explicitly modeled as the `syscall`/`os` split);
  .NET has `Vector128/256/512<T>` + span-level `TensorPrimitives`; Java has
  C2 intrinsics + species-polymorphic `Vector<E>`; ISPC has per-target
  codegen + length-agnostic gang programs. Nobody ships one level alone or a
  third level. https://github.com/golang/go/issues/73787 ,
  https://github.com/golang/go/issues/78902
- **Shape portability is the contract decision**: pulp's native-width-only
  model is .NET's original `Vector<T>` — fixed to the hardware register
  width, now confined by its own docs to "a building block" (TensorPrimitives
  is the decade-later repair). `Simd<T, N>` is Java's platform-agnostic
  species. ISPC documents that programs can "compute different results when run with
  different gang sizes".
  Match the layer to the guarantee the kernel owes its callers: native-width
  = fastest, machine-dependent results; fixed-shape = portable, dispatchier.
  https://learn.microsoft.com/en-us/dotnet/api/system.numerics.vector-1 ,
  https://openjdk.org/jeps/448 , https://ispc.github.io/ispc.html
- **Hardware-varying ops are name-quarantined or vendored — never
  unspecified**: .NET suffixes them (`ReciprocalEstimate`,
  `ConvertToIntegerNative`); Java bundles SLEEF (3.9.0 in JDK 27) for ARM and RISC-V
  vector math; Go's low-level package promises only "best-effort portability". This is
  the design rule `wide` violates with its "explicitly left unspecified"
  trig (see the table above): a portable layer either vendors the libm or
  doesn't ship the op. https://devblogs.microsoft.com/dotnet/performance-improvements-in-net-9/
- **The width-aware layer owns the tail**: ISPC `foreach` is exactly
  chunks_exact + a masked ragged remainder; Java has `fromArray`+mask tails. Crate-level
  APIs should own the tail the way argminmax/TensorPrimitives do, instead of
  pushing remainder loops onto every caller.
  https://ispc.github.io/perfguide.html
- **Timeline realism (why stable-first is right)**: the Java Vector API JEP
  was created 2018-04-06 and is on its **twelfth** incubator round (JEP 537,
  JDK 27), still pre-preview, blocked on Valhalla value classes; Go went
  2022 (dilemma stated) → 2025 (experiment) → 2026 (portable layer, still
  GOEXPERIMENT-gated); .NET went 2014 `Vector<T>` → 2023-24 TensorPrimitives.
  A decade per ecosystem is the norm — `core::simd`'s nightly tenure since
  #86656 is not a scandal, and waiting for it is not a plan.
  https://openjdk.org/jeps/338 , https://openjdk.org/jeps/537

## Choosing, in one paragraph

Need one binary that runs everywhere with runtime dispatch and you want the
least ceremony → `fearless_simd` (accept the `simd: S` boilerplate, COI
caveat, no trig) or `pulp` (faer-proven, sparsely documented, native-width
kernels). You control every build flag and don't need multiversioning →
`wide`. You want plain-stable multiversioning without a crate-specific DSL →
`rten-simd`'s `SimdOp` pattern or the `multiversion` crate. You need
`#![forbid(unsafe_code)]` in your own crate → `archmage`, after reading the kernels.
You need element-type generics above all → `macerator`, accepting "unproven". You are
already on nightly and can pin it → `core::simd` + `multiversion`. Whatever
you pick: "The day of 'fire and forget' portable SIMD has not yet arrived" —
measure, and look at the assembler.
