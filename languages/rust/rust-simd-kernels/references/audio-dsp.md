# Audio/DSP Kernels — Layout, Denormals, Block Sizing

Three portable rules for real-time audio DSP (`audio-blocks`, `Symphonia`, `fundsp`, `CamillaDSP`, `no_denormals`, `cpal`, `rustfft`).

## 1. Process planar; interleave only at the device boundary
- **Planar** (`[[ch0 samples…], [ch1 samples…]]`) is optimal for SIMD; **sequential** (contiguous channels in one allocation) and **interleaved** (`LRLRLR…`) are API/hardware shapes.
- Use `audio-blocks` (`AudioBlock` / `AudioBlockMut` traits) for layout-generic kernels: view types are always real-time safe; owned types allocate in `new()` and must never be constructed on audio threads.
- Interleaved channels defeat autovectorization unless every channel runs the identical operation. Symphonia's `AudioBuffer` is planar; interleave once at the output device boundary.
- Numeric analog (`rustfft`): split real/imag into planar arrays so complex multiplies avoid lane shuffling.

## 2. Kill denormals deliberately — once, at setup
Feedback/IIR loops produce decaying denormal tails (costing 124–284 cycles on older Intel cores). Three production patterns:

### A. FTZ+DAZ once at initialization (`fundsp` pattern)
Set MXCSR `0x9fc0` (FTZ bit 15 | DAZ bit 6 | default exception masks) in feedback node constructors (x86/x86_64 only):
```rust
#[cfg(target_arch = "x86_64")]
#[allow(deprecated)]
unsafe { std::arch::x86_64::_mm_setcsr(0x9fc0); }
```

### B. Portable per-block software flush (`CamillaDSP` pattern)
Check filter state (`s1`, `s2`) after each block and zero subnormals — zero FP-mode changes, works on every target:
```rust
#[inline]
fn flush_subnormals(state: &mut f64) {
    if state.is_subnormal() { *state = 0.0; }
}
```

### C. RAII guard (`no_denormals` crate)
Toggles FTZ/DAZ around a closure and restores on drop, covering **aarch64 FPCR** as well as x86 MXCSR.
- **Caveat**: MXCSR/FPCR writes are serializing barriers — set once at startup, never per-sample. Also note Rust's open FP-environment UB tension (`rust#123123`): prefer per-block `is_subnormal()` when strict UB posture matters.

## 3. Pick block sizes for SIMD width and FFT
- **`fundsp` model**: fixed **64-sample planar `f32x8`-aligned** blocks (`BufferArray`), preallocated via `AudioUnit::allocate` before entering RT threads. 64 samples divides cleanly across 4/8/16-lane SIMD widths.
- **FFT convolution (`CamillaDSP`)**: `FFT_len = 2 * chunk_size` — choose chunk sizes as powers of two or products of small primes (e.g. `1296 = 2^4 * 3^4` good; `1297` prime or `1247 = 29 * 43` bad). Chunk size trades latency for throughput.
- **RT callback budget**: at 44.1 kHz / 512 samples, budget is ~11.6 ms — no locks (priority inversion), no allocations, no I/O, no unbounded syscalls. Verify allocation-freedom in tests with `assert_no_alloc`:
```rust
#[cfg(test)]
assert_no_alloc::assert_no_alloc(|| {
    process_block(&mut audio_buf);
});
```

## Crates & footguns
- `symphonia` (`opt-simd` default) delegates SIMD to `rustfft` and relies heavily on autovectorization (compiler version sensitive).
- **`cpal` PipeWire/ALSA footgun**: versions near `0.16` could negotiate a 1,048,576-frame (~21 s) buffer when only a period count was set (`BufferSize::Default` / `Fixed`); use `cpal >= 0.18` (PR `#1033` fix) and log the negotiated buffer size when latency looks wrong.

## Checklist for RT audio kernels
1. Keep all channel buffers planar (`audio-blocks` views) until the final device output callback.
2. Preallocate all scratch/FFT buffers on non-RT threads (`AudioUnit::allocate`).
3. Flush denormals once at setup (FTZ+DAZ) or per-block via `is_subnormal()` on IIR state.
4. Choose FFT convolution chunk sizes as `2^a * 3^b` (never prime) with `FFT_len = 2 * chunk_size`.
5. Run `assert_no_alloc` in unit tests covering the entire RT callback path.
