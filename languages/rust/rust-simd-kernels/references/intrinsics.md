# Arch Intrinsics, `target_feature`, and Runtime Dispatch (Rung 3)

## Safety model & dispatch skeleton
- Calling a `#[target_feature(enable = "…")]` fn on a CPU lacking the feature is **UB** (exception: `wasm32` fails module load validation).
- **Safe `#[target_feature]` fns** since Rust 1.86; **safe non-pointer `std::arch` intrinsics** inside `#[target_feature]` since Rust 1.87 (`safe_unaligned_simd` wraps pointer loads/stores).
- **Inlining rule**: a callee only inlines when its features are a subset of the caller's. `#[inline(always)]` cannot combine with `#[target_feature]` — keep `#[inline(always)]` on the generic body and `#[target_feature]` **only** at the entry wrapper. Cache `is_x86_feature_detected!` once (`OnceLock`/`AtomicU32`).
```rust
#[inline(always)]
fn kernel_body<V: Vector>(a: &[f32], b: &[f32], out: &mut [f32]) { /* ... */ }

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
- **macOS x86 AVX-512 caveat**: `is_x86_feature_detected!` can false-negative; re-check via `sysctlbyname("hw.optional.avx512vl/…")` if needed.

## Arch specifics & Apple AMX/SME
- **x86_64**: baseline `sse2`. AVX-512 (`F/VL/BW/DQ/CD`) stable since 1.89; AMX/AVX10 nightly. AVX2 vs AVX-512 often need different kernel shapes. LLVM emits `vzeroupper` automatically.
- **aarch64**: NEON baseline (1.59 intrinsics, 1.60 detection). **Feature-attribute stability ≠ intrinsics stability**: `vaddq_f16` stable 1.94, `vdotq_s32` stable 1.98, `i8mm`/`sve` intrinsics nightly (stable SVE works via autovec `-C target-feature=+sve` only).
- **Prefetch**: `_mm_prefetch` needs `unsafe` or `#[target_feature(enable = "sse")]`. On stable aarch64, `prfm pldl1keep` needs inline `asm!`. Software prefetch only pays for irregular predictable accesses (pointer chasing).
- **Apple AMX & SME**: unprivileged userspace AMX works via `.inst`/`asm!` (A13–M4; ~5 KB state); M4 adds streaming-only SME (`smstart`/`smstop`, no `core::arch` intrinsics). Prefer Accelerate (`blas-src`) over hand-rolled AMX.

## Porting C intrinsics
1. Keep C source as parity oracle. 2. Map `-ffast-math`/`#pragma` contraction explicitly (`mul_add` / `algebraic_*`). 3. Replace CPUID with `is_x86_feature_detected!` (cached). 4. Use a `Vector` trait or `fearless_simd`/`pulp` instead of ad-hoc macros. 5. Inline `asm!` is an optimizer black box; for NASM/MASM, build via `cc` or rewrite as intrinsics.

## Instruction-family map
| Family | x86_64 | aarch64 NEON | wasm `v128` |
|---|---|---|---|
| Table lookup (`u8`) | `pshufb`/`vpshufb` | `tbl`/`tbx` (`vqtbl1q_u8`) | `i8x16.swizzle` |
| Lane permute | `vpermd`/`vpermps` | `zip/uzp/trn`, `ext` | `i8x16.shuffle` |
| Compare → bitmask | `vmovmskps`/`pmovmskb` | `shrn` / narrow+shift chains | `i8x16.bitmask` |
| Blend / select | `vpblendd`/`vblendvps` | `bsl`/`bit` | `v128.bitselect` |
| FMA | `vfmadd` (`mul_add`/`algebraic_*`) | `fmla` | `f32x4.relaxed_madd` |
| Int dot product | `vpdpbusd` (VNNI) | `udot`/`sdot` (`smmla` nightly) | `i32x4.dot_i16x8_s` |
| Horizontal reduce | extract + vertical-add tree | `addv` (int); `vaddvq_f32` (float) | `extadd_pairwise` |
| Saturating / widen | `packs`/`adds`, `cvtepu8` | `qadd`/`sqrdmulh`, `uxtl`/`xtn` | `add_sat`, `extend`/`narrow` |
| AES / Carryless / CRC | `aesenc`, `pclmulqdq`, `_mm_crc32` | `aese`+`aesmc`, `pmull`, `crc32x`/`cx` | none |

- **Avoid `hadd`/`vhaddps`** inside loops (≥1.5–2c/instr); accumulate vertically in multiple registers, reduce once after. Use `psadbw` for byte sums.
- **Gather decision**: avoid gathers for sequential, <4 elements, or small fixed strides (use loads + shuffles, 2–10× faster). Use `vgather` only for 4+ elements with unknown masks or vectorized indices; use dword indices, hoist early, and pre-zero destination with `vxor`.

## Recipes & production kernel shapes
- **Compress / left-pack**: AVX2+BMI2 (`pext`/`pdep` + `vpermd`; on pre-Zen3 AMD use broadcast+`vpsrlv` LUT); SSE2 (`shufps` switch or two 128b `pshufb`); AVX-512 (`vpcompressd` to **register** + overlapping unaligned store — compress-to-memory is slow on Zen 4).
- **Mask → indexes**: `trailing_zeros()` / `TZCNT` loop over `movemask` bits.
- **x86 integer multiply**: `i32x4` uses 2× `pmuludq` or SSE4.1 `pmulld`; `i64x2` uses 3× `pmuludq` or AVX-512DQ `vpmullq`. FP neg/abs use XOR/AND sign masks.
- **Proven shapes**: offset-table lookup over remapped distinct bytes (L2/L3-resident); 128 B token-position bitmaps walked with `TZCNT`; NEON nibble-split `vqtbl1q_u8` + `vmull_p64` quote parity; fixed-size `&[u32; 128]` + `(start, len)` branchless binary search (`cmov`); RustFFT's `B=12` AVX2 column-radix register budget (merge twiddle multiply into column FFT to cut transpose round-trips).
