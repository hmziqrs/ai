# Hardware costs — measured per-µarch latency/throughput for kernel decisions

The uops.info numbers below were re-read per instruction on 2026-11-05. Other sources:
Agner Fog's `microarchitecture.pdf` (updated 2026-05-23, with Zen 4 ch. 24 and Zen 5
ch. 25), Dougall Johnson's Firestorm/Icestorm tables (M1/A14 only), and Chips and Cheese
deep dives. Reciprocal throughput (tp) = cycles per instruction, lower is better; "lat" =
latency in cycles; where uops.info gives a loop and an unrolled figure, this file uses
the loop one. These are lower-bound pipeline facts — your benchmarks still decide.

## The 2026 double-pump map (which width to pick per CPU)

| µarch | 512-bit ops | Consequence |
|---|---|---|
| Zen 4 | 1 µop over two 256-bit pipes (half tp); 1×512b load/clk; **512b store per 2 clk** | 512-bit still pays (VFMADD zmm tp 1.00 vs ymm 0.50); stores are the weak spot |
| Zen 5 desktop/server (Granite Ridge/Turin) | full 512-bit **except stores** (256-bit width); 2×512b loads/clk; 1×512b store/clk; 2×512b FMA/clk | go wide; AMD: a 512-bit store takes two dispatch slots and two store-queue entries |
| **Zen 5 mobile — 256-bit** | half throughput for 512-bit ops | do not assume "Zen 5 = 512-bit"; laptop parts differ |
| Intel EMR server | full 512 (VFMADD zmm tp 0.50) | fine, with alignment care |
| Intel Lion Cove (client) / Skymont (E) | **no AVX-512** | 256-bit ceiling on consumer Intel; uops.info has no Arrow Lake rows for zmm forms |
| Intel E-cores (Gracemont→Skymont) | AVX2 itself runs **256-over-128** (Skymont: "256-bit instructions execute as two micro-ops") | AVX2 kernels on N-series laptop chips are the pessimism case |

Sources: Agner ch. 24/25 (https://www.agner.org/optimize/microarchitecture.pdf);
uops.info VFMADD231PS_ZMM (https://uops.info/html-instr/VFMADD231PS_ZMM_ZMM_ZMM.html);
Chips and Cheese Skymont (https://old.chipsandcheese.com/2024/10/03/skymont-intels-e-cores-reach-for-the-sky/).

## Measured instruction costs (uops.info)

| Instruction | Zen 4 | Zen 5 | Intel P | Intel E (ADL/MTL → Skymont) |
|---|---|---|---|---|
| FMA ymm (VFMADD231PS) | lat 4 / tp 0.50 | lat 3–4 / tp 0.50 | lat 4 / tp 0.50 (ICL→MTL-P; ARL-P 0.52) | lat 6 / tp 1.00 → **lat 4 / tp 0.50** (Skymont caught up) |
| FMA zmm | lat 4 / **tp 1.00** | lat 3 / tp 0.50 | EMR 0.50; ICL/TGL/RKL/ADL-P 1.00 | n/a |
| VPERMD ymm (cross-lane) | **lat 4 / tp 0.50 (full rate)** | lat 4 / tp 0.50 | lat 3 / tp 1.00 (ICL→MTL-P, half rate); ARL-P tp 0.50 | lat 6 / tp 2.00 → tp 1.00 |
| VPERMD zmm | tp 1.00 | **tp 0.50** | 1.00 | n/a |
| VPSHUFB ymm | lat 2 / tp 0.50 (Zen 2/3 were lat 1) | **lat 2** / tp 0.50 | lat 1 / tp 0.50 | lat 2 / tp 2.00 → lat 1 / tp 1.00 (Skymont) |
| VHADDPS ymm | tp 2.00 | tp 2.00 | tp 2.00 (Lion Cove 1.50) | ADL-E/MTL-E tp 3.16; Skymont 2.42 |
| 256-bit load | tp 0.50 | tp 0.50 | ICL/TGL/RKL 0.50; **ADL-P→ARL-P 0.33 (3/clk)** | ADL-E/MTL-E tp 1.00; Skymont 0.67 |
| 512-bit load | tp 1.00 | tp 0.50 | tp 0.50 | n/a |
| 512-bit store | tp 2.00 | tp 1.00 | tp 1.00 | n/a |

Load-use latency upper bounds (for unroll depth), from the memory→register column of
https://uops.info/html-instr/VMOVUPS_YMM_M256.html : Intel ≤5c (Skylake through Alder
Lake-P; Arrow Lake-P ≤8c), Zen 4 ≤9c, Zen 5 ≤8c, against Apple's 4c (Dougall Johnson).
Unroll deeper on AMD to cover the longer load latency.
Sources: https://uops.info/html-instr/VPERMD_YMM_YMM_YMM.html ,
https://uops.info/html-instr/VHADDPS_YMM_YMM_YMM.html ,
https://uops.info/html-instr/VMOVUPS_M512_ZMM.html .

## Shuffle and port economics (Intel vs AMD vs Apple)

- **Skylake-class Intel P-cores have one shuffle unit (port 5)** — shuffle throughput
  becomes the bottleneck before you notice; "Sometimes it's even worth using two
  overlapping loads instead of loading once and shuffling" (Peter Cordes,
  https://stackoverflow.com/a/47656883). In-lane shuffles 1c vs lane-crossing 3c on
  Skylake-X; `vpermt2w` needs multiple shuffle-port µops.
- **`vprolq zmm, zmm, 32` swaps neighboring 32-bit elements in 1c on port 0 — dodges
  port 5 entirely** (same answer).
- Blends: `vpblendvb ymm` is multi-µop on Intel P-cores, and Gracemont E-cores "choke
  badly" on its 8 µops (https://stackoverflow.com/a/77713554) — an algorithm great on
  Zen can front-end-disaster an N-series laptop.
- An unaligned 512-bit load that crosses a 64-byte line is a cache-line split; 512-bit
  alignment is worth **15–20% on Skylake-X even over large arrays**
  (https://stackoverflow.com/a/32612833).
- **Cross-lane shuffles are near-free on Apple**: TBL (1- and 2-register), TBX, ZIP, UZP,
  TRN, EXT, and REV64 are latency 2, tp 0.25 (4/cycle) on Firestorm; Icestorm has the same
  latency at half throughput. The exact opposite of x86 — **permute-heavy transpose
  designs that are marginal on x86 are cheap on aarch64/Apple**.
  https://dougallj.github.io/applecpu/firestorm-simd.html
- Horizontal ops never win: VHADDPS ≥1.5–2 c/instr on **every** µarch measured — reduce
  with an extract/shuffle + vertical-add tree, once, after the loop.

## Apple Silicon (M1/A14 — the only generation with published tables)

- FP: FADD 3c, FMUL/FMLA/FCMLA 4c, SDOT/UDOT 3c — all tp 0.25 on P-core, 0.5 on E-core
  (latency identical). FDIV.4s lat 8 / tp 1; FSQRT.4s lat 10 / tp 2. AESE 3c tp 0.25, and
  **AESE+AESMC fuse to 2 µops at unchanged throughput** — keep the pair adjacent.
- Load-use 4c to an ALU input; 3c into the base of another load; +1c when the index
  register comes from a shift-like op; LDP's second register is always 4c. 3 loads/cycle
  P / 2 E.
- **AMX dispatches on the load/store units** (Firestorm units 7/8, Icestorm unit 4 —
  E-cores have AMX too); consecutive AMX ops fuse ("amx + amx… probably fuses to
  something like a stp") — AMX and loads compete for the same slots.
  https://dougallj.github.io/applecpu/firestorm.html
- **Scope warning**: Dougall Johnson's database covers M1/A14 only, and AMX instruction
  *latencies* are not tabulated (port placement only). Do not cite it for later chips.

## Denormals — replace the "~30×/2×" folklore with measured cycles

An FP multiply with normal inputs and a denormal result costs **132 cycles on Lion Cove,
124–127 on Redwood Cove, and about 284 on Crestmont E-cores**; **Skymont (3.35/cycle,
about its FTZ rate of 3.37) and Zen 4 (1.79/cycle vs 1.94) have a fast path**. So the old
"Intel ~30×, AMD ~2×" rule is directionally right on older Intel cores and wrong for
Skymont.
https://chipsandcheese.com/2024/09/27/lion-cove-intels-p-core-roars/ ;
https://old.chipsandcheese.com/2024/10/03/skymont-intels-e-cores-reach-for-the-sky/

## Zen 5 frequency behavior (the AVX-512 downclock answer, refined)

No sharp AVX-512 downclock on the tested Ryzen 9 9900X (contrast an i9-10900X falling from
4.65 to 4 GHz): two 512-bit register FMAs per iteration plus dependent integer adds keep
running at ~5.7 GHz. Heavy 512-bit memory load is different: **IPC throttling** during a
~22–32 ms transition (the FP non-scheduling queue full on up to ~10% of cycles), then a
lower steady clock, with another ~150 MHz shed when a 512-bit add joins the load. Regaining
full clocks takes over 100 ms, and scalar code runs at about 5.3 GHz meanwhile.
https://chipsandcheese.com/2025/03/zen-5s-avx-512-frequency-behavior/

## Zen 5 decode note for fat-encoding kernels

Agner ch. 25: Zen 5 has two decoders, each fetching 32 bytes and decoding 4 instructions per
clock, usable for both sides of a two-way branch, while "Previous microprocessor models from
both AMD and Intel have a bottleneck of 16 bytes of code per clock cycle." Throughputs halve
with two threads per core. EVEX-heavy inner loops should be less front-end-punished than on
older parts, but check instruction length when a tight loop underperforms.

## Vendor-manual layer (AMD SOG / Intel ORM / Arm SOG)

The tables above are third-party *measured*; this section is the vendors' own *policy*
layer. Every number is vendor-documented, not re-benchmarked. AMD 58455 Rev. 1.00 and Intel
248966-051US (October 2026) were read for this file; Arm's N3 and V2 guides were not
reachable in 2026-11 (403), so their numbers below are as transcribed earlier.

- **Width policy per generation = "use the full datapath width."** AMD Zen 5 SOG (PUB 58455
  §2.11.2): "the datapath is 512 bits across all operations, so optimal code operates on
  512-bit (ZMM registers)", and it expects reduced power and increased performance from
  512-bit operations. Treat the rule as generational and re-derive it per target (Zen 5
  *mobile* stays 256-bit per Agner). 512-bit mechanics (58455 §2.6.2.2): a 512-bit load pairs
  the two 256-bit load pipes for one cycle, blocking an integer load on the paired pipe; a
  512-bit store consumes **two dispatch slots and two store-queue entries** — stores are the
  512-bit weak point, matching the measured map.
  https://docs.amd.com/v/u/en-US/58455_1.00
- **Intel's frequency-license model** (ORM §2.6.3) replaces the folklore "AVX-512
  downclocks": three per-core licenses (L0 up to AVX2-light; L1 AVX2-heavy + AVX-512-light;
  L2 AVX-512-heavy), **up to 500 µs to grant** a higher license, **~2 ms return timer**, and
  mixed *light* instructions stacking into a higher license (Xeon Platinum 8180: 110
  AVX-512-light + 20 256-bit-heavy in a 65-cycle window ⇒ L2). Vendor's own verdict:
  frequency-bound DL workloads heavy in AVX-512-heavy instructions gain **1.3–1.5× over AVX2
  despite the lower clock** — go 512-bit when vector ops dominate the mix; the penalty case
  is short/bursty light-vector regions that pay the grant latency.
  https://cdrdv2.intel.com/v1/dl/getContent/671488
- **Flag-toggle economics (denormal/rounding modes are not free to flip).** Intel ORM §3.9.3:
  an **MXCSR write is a serializing instruction** and MXCSR reads have fairly long latency —
  set FTZ/DAZ once at startup, never per region. AMD 58455 §2.11.2: the hardware handles
  denormals with no latency impact on most operations; multiply, divide, and square root may
  re-execute at longer latency, which DAZ and FTZ together avoid. Arm N3 SOG (as transcribed):
  a predicted FPCR control-field change "introduces a barrier which prevents subsequent
  instructions from executing." (Practice recipes for audio/IIR kernels:
  references/audio-dsp.md.)
- **Arm gather + serialized-reduction numbers:** Neoverse V3's SOG lists SVE at a **128-bit
  vector length** and FADDA f32 at lat 6 / tp 1/5
  (https://documentation-service.arm.com/static/6734eb2627eda361ad4da4f4). Transcribed from
  the N3 and V2 guides, not re-opened: both also 128-bit (a third-party write-up agrees for
  V2); gather vs contiguous per clock, N3 contiguous LD1 **3/clk** (lat 6) vs gather **3/4–4/5
  per clk** (lat 6–7; an LLVM scheduling PR agrees on 4/5 for two 64-bit forms), V2
  contiguous 3/clk vs 32-bit-scaled gather **1/2 per clk, lat 10**; FADDA f32 lat 8 / tp 1/2
  (N3), lat 6 / tp 1/5 (V2). That is the vendor data behind this file's tree-reduction rule.
- **Strided loads: shuffle-built beats gather, measured** (Krzikalla, CppCon 2024,
  author-measured): loading a stride-2 struct member via `_mm256_i32gather_pd` runs ~14 / 4 /
  6 GB/s (Broadwell E5-1650v4 / Skylake W-2295 / Zen 2 EPYC 7702) vs ~29 / 40 / 28 GB/s for
  scalar-load + `vmovhpd` + `vinsertf128` construction — a 2–10× gap for fixed small strides,
  confirming both vendors' "avoid gather when indices are known" (decision table:
  references/intrinsics.md).
  https://github.com/CppCon/CppCon2024/blob/main/Presentations/Vectorizing_a_CFD_Code_With_stdsimd_Supplemented_by_Transparent_Loading_and_Storing.pdf
- **Unrolling rules with numbers.** Intel ORM Coding Rule 15: unroll to 16 or fewer
  iterations, or 16/(# conditional branches) when the body has more than one; Example 15-36 =
  an 8-YMM-accumulator reduction to hide FP add latency; Example 2-7: unroll ×2 to place two
  same-cache-line stores back-to-back so they pair. AMD 58455 §2.6.2.1: in multi-stream loops
  place up to **four loads (two if vector/FP) from each stream together** to reduce L1 bank
  conflicts; keep hot loops within the 6.75 K op cache. Measured corroboration for
  "wider-than-native as unroll": on Broadwell, Krzikalla's CFD kernel moved from a 1.05–1.07×
  SIMD *slowdown* at native width to a 0.91–0.94× time ratio at 2× native width (forcing the
  unroll exposed ILP); same deck: SIMD divide costs up to 4.01× scalar time on Broadwell —
  width does not rescue division.
