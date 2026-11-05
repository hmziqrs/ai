# Audio/DSP kernels — layout, denormals, block sizing

Three portable rules the general SIMD ladder does not cover, distilled from the Rust audio
niche (fundsp, CamillaDSP, Symphonia, audio-blocks, no_denormals, cpal, ejmahler's RustFFT
write-ups). All performance numbers are author- or vendor-reported, and none were reproduced
here. Sources and crate facts were re-read on 2026-11-05. FFT-kernel shape rules (register
budgets, transpose cost) live in `references/intrinsics.md` § "RustFFT's kernel-shape rules".

## 1. Process planar; interleave only at the device boundary

- **Planar** (`[[ch0 samples…], [ch1 samples…]]`) is "Standard for real-time DSP. Optimal for
  SIMD/vectorization."; **sequential** (channels contiguous in one allocation) and
  **interleaved** (`LRLRLR…`) are API/hw shapes — the three-layout taxonomy is codified by the
  `audio-blocks` crate (0.7.0), whose `AudioBlock`/`AudioBlockMut` traits make kernels
  layout-generic and whose *view* types "are always real-time safe" (borrowing; the owned types
  allocate in `new()` — "never do this in real-time contexts").
  https://github.com/neodsp/audio-blocks
- Interleaved samples cannot be loaded efficiently into a vector register to process channels
  separately (kyr0, in the Symphonia discussion). Loop-based deinterleaving defeats
  autovectorization, and interleaved data only vectorizes when the *identical* operation applies
  to every channel. Symphonia's `AudioBuffer` stores planar data and offers conversions to
  interleaved output, so interleave once, late, at the output boundary.
  https://github.com/pdeljanov/Symphonia/discussions/294
- The numeric analog (RustFFT): interleaved re/im pairs make "multiplications a little more
  complicated, because we have to shuffle data between lanes". Same rule as the complex-number
  layout guidance in rust-parallel-cache: split what a multiply kernel consumes.

## 2. Kill denormals deliberately — once, at setup

Feedback/IIR loops breed decaying denormal tails; the cost is µarch-specific (measured cycle
counts: references/hardware-costs.md). Three production patterns, and one open Rust caveat:

- **Set FTZ+DAZ once at initialization** (fundsp 0.23): MXCSR `0x9fc0` — FTZ (bit 15) | DAZ
  (bit 6) | default exception masks — set from `Feedback::new` and its sibling constructors in
  `src/feedback.rs`, exactly where denormal tails originate; x86/x86_64 only, no-op elsewhere.
  fundsp does it with `_mm_setcsr`, which has been deprecated since Rust 1.75 ("use inline
  assembly instead"), so it carries `#[allow(deprecated)]`.
  https://github.com/SamiPerttu/fundsp/blob/master/src/denormal.rs
- **Portable per-block software flush** (CamillaDSP): after each block, check the filter state
  with `is_subnormal()` and zero it — `flush_subnormals` in `src/filters/biquad.rs` checks the
  state `s1`/`s2`, so the branch cost amortizes. Works everywhere, no FP-mode change.
  https://github.com/HEnquist/camilladsp/blob/master/src/filters/biquad.rs
- **RAII guard** (`no_denormals` 0.3): flips the flags around a closure and restores on drop;
  covers **aarch64 FPCR flush-to-zero** too, which the hand-rolled x86 snippets lack.
  https://github.com/Sin-tel/no_denormals
- **Flag-toggle economics and the UB caveat**: an MXCSR *write* is a serializing instruction
  (Intel ORM §3.9.3) — set once at startup, never per region (details:
  references/hardware-costs.md). And note the tension: the `_mm_setcsr` docs call modifying
  masking, rounding, or denormal flags immediate undefined behavior ("Rust assumes that these
  are always in their default state"). rust-lang/rust#123123 (open) asks the compiler to stop
  assuming, citing PipeWire, which turns on FTZ and DAZ because "it is the only way to get
  realtime behavior". Prefer the CamillaDSP per-block flush when the UB posture matters; document
  the global-flag choice when you make it.
  https://github.com/rust-lang/rust/issues/123123

## 3. Pick block sizes for the SIMD width and the FFT

- **fundsp**: buffers are always **64 samples, planar, `f32x8`-shaped** (`MAX_BUFFER_SIZE`;
  channels addressed by shift so 8 lanes = 64 f32 per channel), with a stack-backed `BufferArray`
  for allocation-free block processing; `AudioUnit::allocate` preallocates memory before the unit
  enters a real-time context. 64 = a whole number of typical lane counts on every target.
- **FFT convolution (CamillaDSP README, "Choosing chunk size")**: FFT length = **2 × chunk size**,
  so chunks should be powers of two or products of small primes — 1296 (= 2⁴·3⁴, which the README
  misprints as `2^4 * 3^3`) good; 1297 (prime) and 1247 (= 29·43) bad. Chunk size is also the added
  latency dial, so this is a latency-vs-throughput decision, not just speed.
- **Real-time callback budget**: at 44.1 kHz / 512-sample buffers the callback must finish in ~11.6
  ms — no locks (priority inversion), no allocation, no I/O, no unbounded syscalls on the audio
  thread (edwloef's multi-threaded DAW write-up, tested on an 84-node graph). Prove
  allocation-freedom mechanically with the `assert_no_alloc` crate in tests.
  https://edwloef.github.io/posts/real-time-safe-multi-threaded-daw-audio/

## Crates and footguns

- `audio-blocks` (layout-generic RT-safe buffers), `no_denormals` (FTZ/DAZ guard) — DSP companions
  beyond rustfft/symphonia. Symphonia's own `BENCHMARKS.md` warns that it "depends heavily on
  auto-vectorization and LLVM optimizations", so the Rust compiler version may strongly affect its
  decode speed.
- **cpal on PipeWire's ALSA plugin**: commits after v0.16 could end up with a 1,048,576-frame buffer
  when only a period count was set (about 21 s at 48 kHz; reporters saw 15–20 s latency), with
  `BufferSize::Default` and, in #1034, `BufferSize::Fixed`. PR #1033 (merged 2025-11-13) fixed both,
  so use a current cpal (0.18.2 on 2026-11-05) and log the negotiated buffer size when latency looks
  wrong. https://github.com/RustAudio/cpal/pull/1033
