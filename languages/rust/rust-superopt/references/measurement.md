# Measurement — Benchmarks, Parity, Profilers, CI Gates

Put library benchmarks in a **separate workspace member** (`members = ["benchmarks"]`) so intra-crate inlining doesn't overstate speed.

## Criterion skeleton & hygiene
```toml
[dev-dependencies]
criterion = { version = "0.8", features = ["html_reports"] } # Rust 1.86+

[profile.bench]
lto = "thin"
codegen-units = 1
```
```rust
use criterion::{criterion_group, criterion_main, BenchmarkId, Criterion};
use std::hint::black_box; // criterion::black_box deprecated in 0.8

fn bench(c: &mut Criterion) {
    let mut group = c.benchmark_group("kernel");
    for size in [64usize, 4096, 1 << 20] {
        let data = make_input(size);
        group.bench_with_input(BenchmarkId::new("scalar", size), &data,
            |b, d| b.iter(|| kernel_scalar(black_box(d))));
        group.bench_with_input(BenchmarkId::new("simd", size), &data,
            |b, d| b.iter(|| kernel_simd(black_box(d))));
    }
    group.finish();
}
criterion_group!(benches, bench);
criterion_main!(benches);
```
- **Inspect an optimized build**: benchmark with the shipping profile or an explicitly controlled comparison profile. Override dependency optimization only when intentional, and inspect emitted assembly to distinguish loop autovectorization from other vector instructions.
- **Sweep cache regimes**: test below, at, and far above L2 (e.g. 4 KiB, 64 KiB, 4 MiB) to spot memory-bandwidth ceilings.
- **Saved baselines**: `cargo bench -- --save-baseline main`, then `--baseline main`.
- **Verify work happened**: assert a sanity sum; print a weak hash or use `std::hint::black_box` on inputs.
- **Compare interleaved in one session**: thermal/QoS drift makes cross-session absolute ns/op unreliable. For false-sharing probes, force `#[repr(align(128))]` on the packed array to avoid cache-line straddling.
- **Criterion verdicts & loops**: 100k bootstrap samples, 95% CI, ±1% default noise threshold. Outliers (modified Tukey fences) are flagged, not removed. Use `iter` (includes `Drop`) or `iter_batched` (`SmallInput`; avoid `PerIteration` for sub-µs code due to ~350 ns overhead). `divan` defers `Drop` and offers `AllocProfiler`.
- **CLIs & sink fidelity**: `hyperfine` 2.0+ defaults to `--shell=none` (use `-S` for shell syntax, `-w` for warmup, `--prepare` for cold cache). Measure output-heavy CLIs through a real TTY, and pin realistic clocks on staleness-gated code.

## Parity tests against the scalar oracle
Test lengths non-divisible by lane count (`0..2000` covers all residues mod 8/16/32) plus edge values (`0.0`, `-0.0`, `MIN/MAX`, `INFINITY`, `NaN` via `is_nan()`). Scale float tolerance to length AND magnitude:
```rust
let sum_abs: f32 = data.iter().map(|x| x.abs()).sum();
let tol = data.len() as f32 * f32::EPSILON * sum_abs; // dot product: sum |a[i]*b[i]|
prop_assert!((kernel_scalar(&data) - kernel_simd(&data)).abs() <= tol);
```
Integer kernels must match bit-for-bit (use wrapping ops in the scalar oracle if the SIMD path wraps).

## Counting allocations
Wrap `System` in a `GlobalAlloc` with `AtomicUsize` incrementing on `alloc` and `realloc` to count exact heap allocations per structure. For call-site profiles use DHAT / `dhat-rs` or `divan::AllocProfiler`.

## Profiling per OS
Profile **instruction counts** and **allocations** before cycles (much lower variance):
- **Linux**: `perf stat -e cache-references,cache-misses`; `perf mem record/report` (needs PEBS/IBS/SPE); `perf c2c record/report` (`--double-cl`) + `pahole` for false sharing; `setarch -R` (disable ASLR) + `taskset` (P-core pin on hybrid CPUs).
- **macOS**: `xcrun xctrace record --template 'CPU Counters' --time-limit 2s --all-processes --output cc.trace` (Apple Silicon); `mperf` / `darwin-kperf` (root-only). No user-space core pinning (`THREAD_AFFINITY_POLICY` unsupported) and no Valgrind on arm64.
- **Cross-OS**: Tracy for span timelines; `valgrind --tool=cachegrind --cache-sim=yes` on Linux/Intel (flag required; simulates ~2002 AMD Athlon).

## CI perf gates & production validation
- **Variance first**: measure runner CoV (`< 5%` target) before setting gates; size gate thresholds to several × CoV, or aggregate min-of-k.
- **Gate on CIs or rolling history**: require `lower_bound > threshold` (not `upper_bound`), order latency-sensitive suites first to limit thermal drift, or gate against rolling history (`> 4σ` over ~40 runs / `Q3 + 3×IQR` per benchmark).
- **Deterministic gates**: `gungraun` (formerly `iai-callgrind`) runs Callgrind in Linux CI (`--callgrind-limits='ir=5%'`, exits code 3 on regression). Also grep `cargo asm` output in CI to catch silent scalarization across rustc upgrades.
- **Load tests**: validate against Little's Law (`concurrency = throughput × latency`) to catch pipelining/queueing distortions.
- **Production check**: microbenchmarks green-light an investigation; confirm wins in production sampling CPU%, steady-state p90/p99 RSS, and p99 latency.
