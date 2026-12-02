# Hardware Costs — Per-µArch Latency, Throughput, & Width Policy

Reciprocal throughput (`tp`) = cycles/instruction (lower is better); `lat` = latency in cycles. Lower-bound pipeline facts — benchmarks decide.

## The 2026 double-pump map
| µarch | 512-bit ops | Consequence |
|---|---|---|
| Zen 4 | 1 µop over two 256-bit pipes; 1×512b load/clk; **512b store / 2 clk** | 512-bit still wins (`zmm` FMA tp 1.00 vs `ymm` 0.50); stores are weak |
| Zen 5 desktop/server | Full 512-bit **except stores** (2×512b loads & FMA/clk, 1×512b store/clk) | Go 512-bit; stores take 2 dispatch slots + 2 store-queue entries |
| **Zen 5 mobile** | **256-bit datapath** (512-bit ops run at half throughput) | Do not assume "Zen 5 = 512-bit" on laptops |
| Intel EMR server | Full 512-bit (`zmm` FMA tp 0.50) | Align 512-bit loads/stores (15–20% on cache-line splits) |
| Intel Lion Cove / Skymont | **No AVX-512**; E-cores double-pump AVX2 (256-over-128) | 256-bit ceiling on consumer Intel; E-cores are the pessimism case |

## Measured instruction costs (`uops.info`)
| Instruction | Zen 4 | Zen 5 | Intel P (ICL→MTL / ARL) | Intel E (ADL → Skymont) |
|---|---|---|---|---|
| FMA `ymm` (`VFMADD231PS`) | lat 4 / tp 0.50 | lat 3–4 / tp 0.50 | lat 4 / tp 0.50 (ARL 0.52) | lat 6 / tp 1.00 → **lat 4 / tp 0.50** |
| FMA `zmm` | lat 4 / **tp 1.00** | lat 3 / tp 0.50 | EMR 0.50; ICL/ADL 1.00 | n/a |
| `VPERMD ymm` (cross-lane) | **lat 4 / tp 0.50** | lat 4 / tp 0.50 | lat 3 / **tp 1.00** (ARL 0.50) | tp 2.00 → tp 1.00 |
| `VPERMD zmm` | tp 1.00 | **tp 0.50** | tp 1.00 | n/a |
| `VPSHUFB ymm` | lat 2 / tp 0.50 | lat 2 / tp 0.50 | lat 1 / tp 0.50 | lat 2 / tp 2.00 → lat 1 / tp 1.00 |
| `VHADDPS ymm` | tp 2.00 | tp 2.00 | tp 2.00 (Lion Cove 1.50) | tp 3.16 → 2.42 |
| 256-bit load | tp 0.50 | tp 0.50 | ICL 0.50; **ADL→ARL 0.33** | tp 1.00 → 0.67 |
| 512-bit load / store | tp 1.00 / **2.00** | tp 0.50 / 1.00 | tp 0.50 / 1.00 | n/a |

Load-use latency bounds (unroll deeper on AMD): Intel ≤5c (ARL ≤8c), Zen 4 ≤9c, Zen 5 ≤8c, Apple M1 4c.

## Shuffle, port, & Apple Silicon economics
- **Intel P-cores** (ICL–MTL) have **one shuffle unit (port 5)**: cross-lane permutes (`vpermd`, `vpermt2w`) halve throughput; sometimes two overlapping loads beat one load + shuffle.
- **`vprolq zmm, zmm, 32`** swaps adjacent 32-bit lanes in 1c on port 0, bypassing port 5 entirely.
- **`vpblendvb ymm`** is multi-µop on Intel P-cores and **8 µops on Gracemont E-cores** — avoid in hot loops targeting N-series laptops.
- **Apple Silicon (M1/A14 tables)**:
  - `FADD` 3c, `FMUL`/`FMLA`/`SDOT`/`UDOT` 4c/3c at tp 0.25 (P-core) / 0.5 (E-core); `FDIV.4s` lat 8 / tp 1; `FSQRT.4s` lat 10 / tp 2.
  - `AESE+AESMC` fuse to 2 µops at unchanged throughput — keep adjacent.
  - **Cross-lane shuffles (`TBL`, `ZIP`, `UZP`, `TRN`, `EXT`, `REV64`) are near-free** (lat 2, tp 0.25 on P-core) — transpose-heavy designs that lose on x86 win on aarch64.
  - AMX dispatches on load/store units (competes with loads).
- **Horizontal ops (`VHADDPS`) always lose**: accumulate vertically across multiple registers and reduce once after the loop.

## Denormals, frequency, & vendor-manual policies
- **Denormal FP multiply penalty**: **132c** on Lion Cove, **124–127c** on Redwood Cove, **~284c** on Crestmont E-cores; **Skymont and Zen 4/5 have fast paths**.
- **AVX-512 frequency**: Zen 5 sustains ~5.7 GHz on register FMAs (gradual IPC backoff only on heavy 512-bit memory loads; >100 ms to recover). Intel uses per-core licenses (L0/L1/L2, up to 500 µs grant, ~2 ms return): 512-bit wins 1.3–1.5× on vector-heavy loops, loses on bursty light regions.
- **Flag-toggle cost**: MXCSR / FPCR writes are serializing barriers — set FTZ/DAZ once at startup, never per loop.
- **Strided loads & gathers**: shuffle-built stride-2 loads beat `vgather` **2–10×** (avoid gather for known strides).
- **Arm SVE**: Neoverse N3/V2/V3 ship SVE at **128-bit** width (predication, not wider lanes); `FADDA` is serialized (tp 1/5).
- **Unrolling**:
  - Intel ORM: unroll ≤16 iterations; use 8 YMM accumulators to hide FP add latency; unroll ×2 for same-cache-line store pairing.
  - AMD SOG: group ≤4 loads (2 if vector) per stream to avoid L1 bank conflicts; keep hot loops inside the 6.75 K op cache.
  - Wider-than-native (`2×` vector width) acts as forced unrolling and can expose ILP, though SIMD divide stays ~4× slower than scalar on older parts.
- **Zen 5 decode width**: two decoders fetching 32 B and decoding 4 instrs/clk each (vs 16 B/clk bottleneck on older x86) — EVEX-heavy 512-bit loops decode more cleanly on Zen 5.

## Quick pricing rules before writing a kernel
1. **x86 cross-lane permutes** (`vpermd`): cheap on Zen 4/5 (`0.50` tp), half-rate on Intel ICL–MTL (`1.00` tp) — avoid excessive cross-lane shuffles on Intel P-cores.
2. **Apple NEON permutes** (`tbl`/`zip`/`uzp`/`trn`): `lat 2 / tp 0.25` — transpose-heavy kernels are cheap on Apple Silicon.
3. **Horizontal adds (`vhaddps`)**: `>= 1.5–2.0` tp everywhere — always accumulate vertically and reduce once after the loop.
4. **512-bit stores**: `tp 2.00` on Zen 4, `1.00` on Zen 5 / Intel EMR, unavailable on Zen 5 mobile & consumer Intel — keep store-heavy kernels 256-bit unless targeting server/desktop Zen 5.
