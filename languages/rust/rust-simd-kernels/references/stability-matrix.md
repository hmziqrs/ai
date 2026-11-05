# Stability matrix — what Rust exposes per ISA, and how to detect it

The reference for "is X stable yet?" and "what's the baseline on Y?".
Rust-side facts verified 2026-09-28 by compile tests on rustc 1.98.1 stable /
1.100–1.101 nightly, toolchain sweeps 1.72–1.98, `rustc --print cfg /
--print target-features`, and rust-src greps; re-verified 2026-11-05 on 1.99.1
stable / nightly 1.101.0 (2026-10-31), with every tracking issue below still open.
ISA claims closed against primary sources are marked.

## Version timeline (the numbers people get wrong)

| Since | What |
|---|---|
| 1.27 | `is_x86_feature_detected!` (CPUID) |
| 1.59 | aarch64 NEON intrinsics |
| 1.60 | `is_aarch64_feature_detected!` |
| 1.81 | `core::hint::assert_unchecked` (length/alignment proofs for autovec) — not 1.79, a common error |
| 1.82 | wasm32 `relaxed-simd` intrinsics |
| 1.86 | **safe fns may carry `#[target_feature]`** (PR #134090) — not 1.87, a common error; also SSE2 required for i686 |
| 1.87 | most `std::arch` intrinsics callable in safe code given enabled features ("which don't take pointer arguments") |
| 1.88 | `slice::as_chunks` |
| 1.89 | **AVX-512 (whole avx512* family) target features + intrinsics** |
| 1.93 | s390x runtime detection |
| 1.94 | `vaddq_f16` (fp16 NEON intrinsic) |
| 1.98 | `vdotq_s32` (dotprod intrinsic); **`algebraic_add()` etc. — float reassociation and FMA contraction on stable** |

## Baselines per target (verify your own: `rustc --print cfg`)

- **x86_64**: `fxsr, sse, sse2` — verified; nothing wider, ever, by default.
- **i686**: SSE2 by default (since 1.86/1.87 it is *required*); pre-SSE2
  hardware means `i586-*` targets.
- **aarch64**: NEON mandatory and baseline. Target-specific extras exist —
  e.g. `dotprod` is in the `aarch64-apple-darwin` baseline (why a u8·u8 dot
  autovectorizes to `udot.4s` there); don't assume it elsewhere.
- **wasm32**: nothing vector by default — `simd128` and `relaxed-simd` are
  stable but **strictly opt-in** (`-C target-feature=+simd128`), and wasm has
  **no runtime detection** (two-binaries-plus-JS-detection is the documented
  pattern).
- **The middle-ground knobs**: `-C target-cpu=x86-64-v2/v3/v4` raise the
  whole baseline between plain x86_64 and per-feature enables — the shippable
  way to say "our fleet has AVX2" (v3) without runtime dispatch.

## Stable vs nightly per feature family (2026-09)

| Family | Status | Tracking issue / note |
|---|---|---|
| AVX-512 (whole family) | **stable 1.89** | compile-verified on 1.99.1: `_mm512_add_epi32`, `_mm512_madd52lo_epu64`, `_mm512_add_ph` |
| SVE / SVE2 attributes | **stable** (verified 1.72→1.99) | attributes only |
| SVE / SVE2 intrinsics | **nightly** | stdarch_aarch64_sve **#145052** (`core::arch::aarch64` has the modules on nightly); stable-SVE via autovec only (else asm) |
| SME / SME2 / sve2p1+ | **nightly** | aarch64_unstable_target_feature **#150244**; **no SME intrinsics module exists at all**; `-Ctarget-feature=+sme` warns today, hard error coming (rust#162235) |
| Intel AMX (`amx-tile`/`amx-int8`/…) | **nightly** | x86_amx_intrinsics **#126622** |
| AVX10.1 / AVX10.2 | **nightly** | **#138843**; **the evex512 gap**: rustc has *no negative target features* and auto-enables `evex512` whenever any avx512* feature is on, so `avx10.N-256` (256-bit-only AVX10) **cannot be expressed in Rust** — GCC/Clang default evex512 on and allow `-no-evex512` (sayantn, internals t/21239, 2024-07-24) |
| avx512 stability is Intel-policy-contingent | merged in 1.89 only because **Intel's whitepaper dropped AVX10.N-256**, with compiler-team MCP #827 as the backward-compat escape hatch (sayantn, rust#111137 comment, 2025-03-22) — an AVX10 reversal could reopen surface | rust-lang/rust#111137 |
| `apxf`, `amx-fp8`, `amx-movrs`, `amx-avx512` | **nightly** | present in rustc 1.98.1's x86_64 target-feature list |
| RISC-V RVV | **nightly** | **#150257**; `core::arch::riscv64` contains **no RVV intrinsics module**; detection #111192; stable RVV via autovec carries a `-Ctarget-feature: v` *warning* on stable; stdarch's packed-SIMD `p.rs` is unstable (#114544) with a FIXME noting the **P extension is unratified** |
| `portable_simd` / `core::simd` | **nightly** | **#86656**, `needs-rfc`, no date; API churning (SimdFloat import broke on 1.100) |
| LoongArch LSX/LASX intrinsics | **nightly** | **#117427** (runtime detection is nightly too: #117425) |
| s390x intrinsics | nightly | #130869 (detection stable 1.93) |
| powerpc/powerpc64 intrinsics | nightly | #111145 |
| 32-bit Arm `is_arm_feature_detected!` | unstable | #111190 (NEON intrinsics in `core::arch::arm` exist) |
| wasm `simd128` / `relaxed-simd` intrinsics | **stable 1.82**, opt-in | no runtime detection; wasm is the documented exception to the target_feature UB rule (load-time validation, not UB) |

## Runtime detection matrix

| Macro | Status | Mechanism |
|---|---|---|
| `is_x86_feature_detected!` | stable 1.27 | CPUID |
| `is_aarch64_feature_detected!` | stable 1.60 | macOS `sysctlbyname("hw.optional.arm.FEAT_*")` / Linux `getauxval(HWCAP/HWCAP2)` |
| LoongArch | nightly | #117425 (`std/src/lib.rs` on 1.99.1 marks `is_loongarch_feature_detected!` unstable) |
| s390x | stable 1.93 | std_detect |
| PowerPC / MIPS | nightly | #111191 / #111188 |
| RISC-V | nightly | #111192 |
| wasm | none | build-time only |

Compile-time `cfg(target_feature)` is always available on all of them.
macOS-x86 AVX-512 caveat: detection can false-negative; rten-simd re-checks
via `sysctlbyname` (golang/go#43089).

**Detection has a per-check cost** (raphlinus, "Better codegen for CPU
feature detection", internals t/22083, 2024-12-27): `is_x86_feature_detected!`
does **an atomic load of its cached result per evaluation** — an &&-chain
of features re-loads per feature, detection *inside a loop* "has very poor
performance", and when one function calls another, both must repeat the detection.
Hoist detection out of loops into a once-per-entry bool (or use a
dispatch-token crate: pulp/fearless_simd/archmage). The `cpufeatures`
crate caches with the same atomics-as-std pattern; a "dynamically constant"
semantics fix was proposed but not landed.

Related confusion worth correcting once: `cfg!(target_feature = "fma")`
reflects the **compile-time** target and is false under default flags —
defaults "are usually pretty paltry… FMA… doesn't get added until you use
the x86-64-v3 level" (BurntSushi, users t/91243). `is_*_feature_detected!`
is the runtime truth.

## Downclocking and width policy (the "is AVX-512 safe" answer)

- **History**: pre-Ice-Lake Intel reduced the frequency of *all* cores under
  AVX-512; fixed in Ice Lake (2019); AMD never had the issue. 2021 Alder Lake shipped AVX-512 firmware-disabled
  (usable only with E-cores off) and it was **physically fused off in 2022
  steppings**. Later Intel server CPUs dropped fixed offsets.
- **Zen 4 double-pumping is measured fact, not inference** (uops.info, re-read
  2026-11-05; AMD's Zen 4 Software Optimization Guide is pub. 57647): VADDPS ymm at
  0.50 CPI vs VADDPS zmm at 1.00 CPI on Zen 4 (same latency 3, 1 µop, same FP23
  port) — a 512-bit op
  is one retire-µop occupying its 256-bit pipe for two cycles. Zen 5 does zmm
  at 0.50. Zen 5 has no fixed offsets (512-bit reg-reg FMA sustained ~5.7 GHz, with
  gradual IPC-driven backoff under heavy 512-bit memory load and over 100 ms to regain
  full clocks; Chips and Cheese, numbers in references/hardware-costs.md).
- **Policy**: prefer 256-bit on pre-Ice-Lake Intel targets. rustc's autovectorizer
  follows the target CPU (measured on 1.99.1): `x86-64-v4`, `skylake-avx512`, and
  `icelake-server` stay on ymm; `znver4`, `znver5`, and bare `+avx512f,+avx512vl` use
  zmm. `prefer-256-bit` is rejected in `#[target_feature]`, warns as unknown and
  unstable in `-C target-feature`, and `cfg` on it compiles but evaluates false.
  Explicit 512-bit kernels pay on Zen 4/5 desktop and server parts and Ice Lake+ Intel;
  **not** on Zen 5 mobile (256-bit datapath) or any current consumer Intel (fused off) —
  full map in references/hardware-costs.md. The survey's verdict on Zen 4
  double-pumping was that it "still smoked" Intel anyway.
- **AVX10**: Revision 3.0 (March 2025) is the revision that made **512-bit
  the only vector length** — verified from Intel's own whitepaper PDF
  (356368-003US, created 2025-03-13): Rev 3.0 "Removed references to 256-bit
  maximum vector register size…"; secondary coverage attributing this to
  Rev 2.0 (which only removed the 32-bit mask-register limitation) is wrong.
  Corroborated by Intel's compiler team on gcc-patches (2025-03-19): "all the
  platforms will support 512 bit vector width". The 2026 survey adds that AVX-512
  "is becoming mandatory in upcoming Intel CPUs via its rebranding into AVX 10.2".

## SVE/SME architecture facts (primary sources)

- **SVE2 is mandatory from Armv9.0-A; SME/SME2 are optional.** From LLVM's
  own `AArch64Features.td` (llvm-project main): `HasV9_0aOps.DefaultExts`
  includes FeatureSVE *and* FeatureSVE2; FEAT_SME is grouped under Armv9.2
  extensions, FEAT_SME2 under v9.3, and **neither appears in the default set
  of any base architecture through v9.7a**. rustc mirrors this
  (`("sve2", Stable, &["sve"])` vs unstable `sme`/`sme2`/`sme2p1`), and no
  built-in rustc aarch64 target enables sve/sme by default. (Arm's own ARM
  DDI 0602 was unreachable — developer.arm.com 403s — so LLVM + rustc are the
  primary sources here.)
- Survey's hardware reality check: SVE "in 2025 it is still mostly on paper";
  in 2026 SVE is "pretty much useless" because SVE2 ships at 128-bit width; RISC-V RVV
  irrelevant in 2026 (with pushback: SpacemiT K3 ships RVV 1.0 with vlen
  256/1024, SiFive X280 is in Google TPUs). A commenter's claim that SVE
  ships in the two latest Google Pixel and MediaTek CPU generations was not
  independently verifiable — treat as hearsay.
- **On Apple M4, SVE exists only in streaming (SSVE) mode** — M4 CPU cores
  have no regular SVE outside `smstart`/`smstop` (see references/intrinsics.md
  for the AMX/SME access mechanics).
- Rust's official 2026 goal (rust-lang/rust-project-goals#270, "Sized Hierarchy
  and Scalable Vectors", open) lands SVE intrinsics first; for SME its text is "Begin
  design work". The language blocker is in the goal's title: scalable registers need
  a new sized hierarchy.

## wasm32 details

- `simd128` and `relaxed-simd` are both stable but strictly opt-in; no
  runtime detection; unsupported features fail at module-load validation —
  the documented exception to the target_feature UB rule.
- **Engine support for SIMD128**: Chrome/Edge 91, Firefox 89, Safari 16.4,
  Node 16.4 — universal.
- **relaxed-simd browser matrix (re-read 2026-11-05)**: Chrome 114 (caniuse, MDN
  BCD, and webassembly.org agree); Firefox 145 (Bugzilla 1930192 "ride the trains",
  fixed 2025-10-08, milestone 145; webassembly.org says 145, MDN BCD says 146, and
  caniuse still lists it flag-only); **no stable Safari support** (webassembly.org:
  JavaScriptCore flag; MDN BCD: preview; caniuse: no, through 27.2). Node 21.0. Do
  not assume relaxed-simd is safe for general web deployment.
- **memory64** (not SIMD, but users ask; webassembly.org features.json, 2026-11-05):
  Chrome 133, Firefox 134, Node 24; Safari only in Technology Preview 251. It carries a
  **10% to 100%+ slowdown vs 32-bit wasm** from per-access bounds checks ("The only reason
  to use Memory64 is if you actually need more than 4GB of memory", SpiderMonkey blog,
  2025-01-15), and the JS API caps memories at 16 GB.
- **wide-arithmetic** (i64 add-with-carry and wide multiply, replacing
  `__multi3`-style sequences with `adc/sbc/umulh`): **phase 4, on by default in no
  browser**. Chrome, Node, and Wasmtime need a flag; Firefox enables it in Nightly and
  needs a pref in Beta/Release; Wasmer 7.1, Wasmi 0.42, and Wasm3 0.9.2 ship it. Toolchain
  support: rust-lang/rust PR #132077 and LLVM PR #111598.
  Sources: https://raw.githubusercontent.com/WebAssembly/website/main/features.json ,
  https://spidermonkey.dev/blog/2025/01/15/is-memory64-actually-worth-using.html ,
  https://github.com/WebAssembly/wide-arithmetic/blob/main/proposals/wide-arithmetic/Overview.md

## Survey hardware datapoints (for fleet decisions)

- Firefox hardware survey, as cited by Shnatsel (the dashboard itself could not be
  fetched): his 2025 article says "only 75% of systems" have AVX2; his 2026 article
  says "15% of x86 CPUs… still not having AVX2". Two editions, two figures.
- Steam hardware survey, October 2026 (primary): AVX2 95.17%, AVX-512F 24.28%,
  SSE4.2 97.78%. It skews to gaming systems. (The 2026 article quotes 23.9%.)
- Windows 11's floor is disputed: swiftcoder said AVX2; ack_complete replied "Pretty
  sure it only actually currently needs SSE4", plus POPCNT. Hedged HN comments, not
  Microsoft documentation. Press coverage of Windows 11 24H2 builds reports SSE4.2 and
  POPCNT as boot requirements (https://www.tomshardware.com/software/windows/microsoft-updates-windows-11-24h2-requirements-cpu-must-support-sse42-or-the-os-will-not-boot),
  which is about x86-64-v2; Microsoft's processor-requirements pages name neither. Some games
  now ship AVX2-hard requirements (tancop).
- Linux floors are moving up: RHEL 10 requires x86-64-v3
  (https://access.redhat.com/solutions/7066628), and Canonical said it would build opt-in
  amd64v3 variants of all packages for Ubuntu 26.04 while plain amd64 stays the default
  (https://discourse.ubuntu.com/t/introducing-architecture-variants-amd64v3-now-available-in-ubuntu-25-10/71312).
- NEON ≈ AVX2-quality: the same base64 algorithm ran 1.5–2× faster on NEON
  than AVX2, and 2× slower than AVX-512 (survey figures). On Apple, cross-lane shuffles
  are near-free (lat 2, 4/cycle on M1) — see references/hardware-costs.md before pricing
  aarch64 permutes from x86 intuitions.
- Subnormal math (the survey's ~30× Intel vs ~2× AMD is superseded by measurements): a
  denormal FP-multiply result costs **132 cycles on Lion Cove, 124–127 on Redwood Cove,
  about 284 on Crestmont**, while Skymont and Zen have a fast path (Chips and Cheese;
  references/hardware-costs.md).
- LLVM sometimes emits AVX-512 scatter/gather when autovectorizing, hurting
  performance 1.75× on Intel and 4× on AMD; the survey's author believes it takes
  `-C target-cpu=` to hit but hasn't extensively tested it. Permission to vectorize
  is not always a win; check the asm (references/autovectorization.md).
