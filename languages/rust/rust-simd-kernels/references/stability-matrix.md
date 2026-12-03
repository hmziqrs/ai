# Stability Matrix — Per-ISA Baselines, Tracking Issues, Detection

## Rust version milestones
| Since | Capability |
|---|---|
| 1.27 / 1.59 / 1.60 | `is_x86_feature_detected!`, aarch64 NEON intrinsics, `is_aarch64_feature_detected!` |
| 1.81 | `core::hint::assert_unchecked` (not 1.79) |
| 1.82 | `wasm32` `relaxed-simd` intrinsics |
| 1.86 | **Safe fns may carry `#[target_feature]`** (not 1.87); SSE2 required for `i686` |
| 1.87 | Safe compute `std::arch` intrinsics (non-pointer) inside `#[target_feature]` |
| 1.88 | `slice::as_chunks` |
| 1.89 | **AVX-512 (`avx512*` target features + intrinsics)** |
| 1.93 / 1.94 | `s390x` runtime detection / `vaddq_f16` (NEON `fp16`) |
| 1.98 | `vdotq_s32` (`dotprod`) & **`algebraic_add/mul` (stable FP reassociation + FMA)** |

## Target baselines (`rustc --print cfg`)
- **x86_64**: inspect the target's feature defaults with `rustc --print cfg --target <triple>`. Raise the floor with `-C target-cpu=x86-64-v2`, `v3`, or `v4` when the deployment's supported CPU inventory allows it. For a mixed fleet, dispatch optional extensions at runtime.
- **i686**: SSE2 required since 1.86/1.87 (use `i586-*` for pre-SSE2).
- **aarch64**: NEON mandatory. `aarch64-apple-darwin` enables `dotprod`, `fp16`, `aes`, `crc`, `sha2`, `sha3` by default; `aarch64-unknown-linux-gnu` enables `neon` only.
- **wasm32**: no SIMD by default, no runtime detection (unsupported features fail load-time validation, not UB).

## Stable vs nightly feature matrix
| Family | Status | Notes / tracking |
|---|---|---|
| AVX-512 (`F/VL/BW/DQ/CD/IFMA/FP16`) | **stable 1.89** | Intel-policy-contingent (`#111137`) |
| SVE / SVE2 | attributes **stable**; intrinsics **nightly** | `#145052`; stable SVE via autovec (`-C target-feature=+sve`) only |
| SME / SME2 / `sve2p1+` | **nightly** | `#150244`; no intrinsics module; `+sme` warning becoming error (`#162235`) |
| Intel AMX / AVX10 | **nightly** | `#126622` / `#138843` (`avx10-256` unsupported — rustc has no `-no-evex512`) |
| RISC-V RVV | **nightly** | `#150257`; no `core::arch::riscv64` RVV module; `+v` warns on stable |
| `portable_simd` (`core::simd`) | **nightly** | `#86656` (`needs-rfc`, API churning) |
| LoongArch / PowerPC / s390x intrinsics | **nightly** | `#117427` / `#111145` / `#130869` (`s390x` detection stable 1.93) |
| `wasm32` `simd128` / `relaxed-simd` | **stable 1.82** | Opt-in (`-C target-feature=+simd128`); load-time validation |

## Runtime detection matrix & cost
| Macro | Status | Mechanism |
|---|---|---|
| `is_x86_feature_detected!` | stable 1.27 | CPUID (macOS x86 AVX-512 can false-negative; check `sysctlbyname`) |
| `is_aarch64_feature_detected!` | stable 1.60 | macOS `sysctlbyname`, Linux `getauxval` |
| `s390x` | stable 1.93 | `std_detect` |
| LoongArch / PowerPC / MIPS / RISC-V / 32-bit Arm | **nightly** | `#117425` / `#111191` / `#111188` / `#111192` / `#111190` |
| `wasm32` | none | JS `WebAssembly.validate` + dual builds |

- **Detection cost**: `is_x86_feature_detected!` performs an atomic load per check — **hoist out of loops** into a once-per-entry `bool` or use a dispatch-token crate (`pulp`, `fearless_simd`, `archmage`).
- **`cfg!(target_feature = "…")`** reflects **compile-time** flags only, never runtime CPU capabilities.

## Width policy & SVE/SME
- **AVX-512 policy**: prefer 256-bit on pre-Ice-Lake Intel; 512-bit pays on Zen 4/5 desktop/server & Ice Lake+ Intel, **not** Zen 5 mobile (256-bit) or consumer Lion Cove/E-cores (no AVX-512). `rustc` keeps `x86-64-v4`/`skylake-avx512`/`icelake-server` on `ymm`, while `znver4`/`znver5`/`+avx512f,+avx512vl` use `zmm`.
- **SVE/SME**: SVE2 is mandatory in Armv9.0-A (ships at 128-bit on Neoverse V2/V3/N3); SME/SME2 are optional (`M4` SVE is streaming-mode only via `smstart`/`smstop`).

## `wasm32` engine support matrix
| Feature | Chrome | Firefox | Safari | Node | Notes |
|---|---|---|---|---|---|
| `simd128` | 91 | 89 | 16.4 | 16.4 | Safe across browsers/Node (test WebViews) |
| `relaxed-simd` | 114 | 145 | **flag only** | 21.0 | Needs dual builds + JS `WebAssembly.validate` |
| `memory64` | 133 | 134 | TP 251 | 24 | 10–100%+ slowdown; use only if >4 GB RAM needed |
| `wide-arithmetic` | flag | Nightly | flag | flag | Standalone runtimes (Wasmer/Wasmi) ship it |
