# Measurement — benchmarks, parity tests, profilers, CI gates

The verification backbone for every optimization this skill family makes.
Every rung of every ladder ends with the same two questions: *is it
faster?* and *is it still correct?* Both need machinery written once, up
front. Snippets below were compiled and run on rustc 1.99.1 (2026-11-05).

## Where benchmarks live: a separate workspace member

**In-crate benchmarks overstate library speed.** "Rust inlines functions
freely within a crate but not across crate boundaries without explicit
`#[inline]` or LTO… in-crate benchmarks can present significantly better
performance than what users of your library will actually experience. This
problem is not specific to Gungraun." (Gungraun best-practices docs — the
maintainers of iai-callgrind/Gungraun, whose whole product is benchmark
accuracy.) Put benchmarks in their own workspace member
(`members = ["benchmarks"]`); the `[[bench]]` skeleton below inside the
library crate is the lazy exception, acceptable only for quick local A/B of
a binary's own code — not for numbers you publish or gate on.
https://raw.githubusercontent.com/gungraun/gungraun/main/docs/src/best_practices.md

## Criterion benchmark skeleton

Criterion 0.8 needs Rust 1.86+; its home is now
[criterion-rs/criterion.rs](https://github.com/criterion-rs/criterion.rs).

```toml
[dev-dependencies]
criterion = { version = "0.8", features = ["html_reports"] }

[[bench]]
name = "kernel"
harness = false
# In-crate = the lazy exception (see "Where benchmarks live" above): fine
# for quick local A/B of a binary's own code, not for numbers you publish
# or gate on. Prefer a separate `benchmarks` workspace member.

[profile.bench]
# inherits release; pin these for stable A/B comparisons
lto = "thin"
codegen-units = 1
```

```rust
// benches/kernel.rs
use criterion::{criterion_group, criterion_main, BenchmarkId, Criterion};
use std::hint::black_box; // criterion::black_box is deprecated in 0.8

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

## Benchmark hygiene — violations produce phantom "8× wins" that evaporate

- **Release only.** Never trust debug-mode relative numbers: LLVM
  autovectorizes at opt-level 2 and 3 only (measured on rustc 1.99.1/LLVM
  23.1.1: zero vector instructions at 0, 1, s and z), and `opt-level = "z"`
  prevents inlining (simdutf8 documents this). SIMD-heavy crates like
  zune-jpeg specifically warn their intrinsics perform poorly in debug
  builds — give such packages `opt-level = 3` in the dev/bench profile.
- **Size the input across cache regimes.** Include sizes *below*, *at*, and
  *far above* L2 (e.g. 4 KiB, 64 KiB, 4 MiB — know your L2; an M3 Max has
  16 MiB shared per 6 P-cores, 4 MiB for the 4 E-cores). SIMD speedups often
  exist only in the L1/L2 regime and vanish on DRAM streaming — that shape
  is the roofline signal that the loop is memory-bound and belongs to
  rust-parallel-cache, not to wider vectors.
- **Prevent dead-code elimination.** Criterion's `iter` black-boxes the
  routine's return value; wrap the *inputs* in `std::hint::black_box` so
  constants don't fold away.
- **Compare against a saved baseline** — save once, compare after:
  `cargo bench -- --save-baseline main`, then
  `cargo bench -- --baseline main`. Machine noise otherwise masquerades as
  improvement; changes within criterion's noise band are not wins.
- **Verify the work actually happened.** Sum a sanity total and assert it —
  the 4×20M false-sharing probe asserts 80,000,000 increments. This is not
  paranoia: SpacetimeDB published — and honestly corrected — a SQLite
  benchmark whose queries never executed, so it was measuring only Node.js
  (corrected figure: ~3,200 TPS;
  [Let's talk benchmarks](https://spacetimedb.com/blog/benchmarking)).
- **Best-of-N, wall power, quiet machine, several runs.**

### Lessons from the false-sharing measurements (six sessions, M3 Max)

The 4-atomic-counters probe (4 threads × 20M increments, best-of-3, sums
verified) is the canonical cautionary tale for absolute numbers:

- **Packed vs per-line is ~7–18× across six sessions on one M3 Max; latest
  run 2026-11-05 on rustc 1.99.1 measured 7.0–7.5× (packed 7.9–8.5,
  CachePadded 1.05–1.18 ns/op).** The direction and order of magnitude are
  the teachable fact; the ratio itself moves, so re-measure it rather than
  quoting one value as a constant.
- **The absolute ns/op figures were NOT reproducible across sessions**:
  packed measured 48.8 → 36.7–37.1 → 8.0–8.5 → 6.21 → 7.9–8.5 ns/op; padded
  measured 3.4–3.9 → 2.7 → 0.47–0.50 → 0.49 → 1.05–1.18. Machine load, QoS
  placement, and thermal state were undetermined. **Compare variants
  interleaved in one session and commit same-run deltas, never absolute
  ns/op, as regression baselines.**
- **Straddle hazard**: an unaligned deliberately-packed probe array can
  straddle a cache-line boundary and understate the penalty ~2–4× (measured
  2.1–3.8 vs 8.0–8.5 ns/op before forcing alignment). Force
  `#[repr(align(128))]` on the packed probe when measuring false sharing.
- **Ordering is rarely a lever on a contended `fetch_add`.** On x86_64
  `Relaxed` and `SeqCst` compile to the same `lock xadd` (checked in the
  asm). On M3 they are `ldadd` vs `ldaddal`, and the 2026-11-05 run measured
  7.9–8.5 vs 8.6–8.9 ns/op. Measure your target before claiming an
  atomic-ordering win.

## What criterion's verdict actually says (and its timing-loop taxonomy)

Reading criterion output honestly requires knowing the machinery (criterion.rs
book, defaults checked in the 0.8.2 source):

- **Comparison statistics**: 100,000 bootstrap samples by default, 95%
  confidence intervals, and a t-test where the p-value is the fraction of
  bootstrapped t-scores more extreme than the measured one. Below a
  configurable noise threshold (default **±1%**, `noise_threshold: 0.01`)
  changes are reported as "Change within noise threshold" — the four verdict
  labels are "Performance has improved/regressed", "No change in performance
  detected" (not significant), and "within noise threshold". Use that
  vocabulary; don't re-derive significance from point estimates.
- **Outliers are classified, never removed**: modified Tukey fences (mild
  at 1.5×IQR beyond quartiles, severe at 3×IQR) — criterion warns and plots
  them because its slope estimator is outlier-*sensitive*; it does not
  filter them for you. If you need robust aggregation, do it explicitly
  (min-of-k), don't rely on criterion having handled it.
  https://bheisler.github.io/criterion.rs/book/analysis.html ,
  https://bheisler.github.io/criterion.rs/book/user_guide/command_line_output.html
- **hyperfine's outlier detection is named and different**: the
  Iglewicz–Hoaglin (1993) modified Z-score with threshold 1.4826×10 ≈ 14.8
  (`src/outlier_detection.rs`). Since 2.0.0 (2026-10) it runs commands directly by
  default (`--shell=none`); pass `-S` when a command needs shell syntax. Use `-w`
  for warmup and `--prepare 'sync; echo 3 | sudo tee /proc/sys/vm/drop_caches'`
  for cold-cache runs (prepare commands always run in a shell).
  https://github.com/sharkdp/hyperfine
- **Timing-loop choice is an overhead decision** (criterion): `iter` has
  effectively zero measurement overhead but **counts Drop inside the
  loop** and allows no per-iteration setup; `iter_with_large_drop` defers
  destruction (memory uncontrolled on long runs); `iter_batched`/
  `iter_batched_ref` take setup + routine closures with `BatchSize`.
  `SmallInput` is the sane default. **`PerIteration` has the worst overhead**,
  which criterion's docs put around 350 ns, so it distorts anything measured in
  the hundreds of nanoseconds. For allocating code, `iter` measures
  alloc+dealloc; choose the loop that matches which side you intend to measure.
  https://bheisler.github.io/criterion.rs/book/user_guide/timing_loops.html
- **Divan's robust alternative**: iterations double per sample until a
  sample's duration reaches 100× the timer's precision (Chen & Revels,
  "Robust Benchmarking in Noisy Environments"); destructors of returned
  values run *after* the sample is recorded (deferred drop — a bench
  returning a value measures construction, not deallocation); AllocProfiler
  can report allocation counts as a first-class metric.
  https://nikolaivazquez.com/blog/divan/
- **matklad's black_box-free scaffold** complements criterion for
  end-to-end loops: make inputs runtime-overridable via an env var with a
  compile-time default (defeats constant folding, and gives free parameter
  sweeps without recompiling), and **print a weak hash of all outputs** —
  it defeats dead-code elimination *and* doubles as a correctness canary
  when you break the code while optimizing. He calls `black_box` "dragon oil",
  because it has no meaning in terms of semantics-preserving transformations.
  https://matklad.github.io/2025/12/09/do-not-optimize-away.html

## Benchmark sink fidelity — measure through the sink production uses

hyperfine (and most harnesses) discard stdout by default. hexyl's ANSI-color
optimization (emit color prefixes only on change) measured ~1.09× under
hyperfine but **almost 2–3× in a real terminal**; the PR calls the hyperfine
number "an artificial measurement". Output-heavy CLIs must be measured through
the same sink users see (a TTY), because terminal rendering can dominate. Same
class of lesson, data side: a market-data team's harness hardcoded a future `now`,
tripping a staleness gate so the merge stage processed an **empty set**. The
harness said JSON parsing was 72% of the work, so they shipped a simd-json swap,
and production CPU stayed at 73%. Their rule: "A benchmark number that looks too
good is a bug in the benchmark until proven otherwise"; the tell was 0.09 ms merge
stages. Pin realistic clock inputs to code paths with time/staleness gates.
https://github.com/sharkdp/hexyl/pull/176 ;
https://dev.to/markettrace/the-day-format-ate-half-our-cpu-hunting-allocations-in-a-rust-hot-path-2a0l

## The sharkdp fair-comparison checklist (for benchmark tables you publish)

From fd's README benchmark section and hexyl/fd PR threads — the methodology
behind comparisons people actually trust:

- **Flag equivalence** between compared tools (fd needs `-u` to match find's
  traversal); **disclose cache state** ("warm" pre-filled; cold-cache results noted
  as same-trend); **verify result parity, not just timing** ("both tools found the
  exact same 546 files").
- **Include external reference binaries as anchors** in the table
  ([fd PR #1422](https://github.com/sharkdp/fd/pull/1422) has bfs and find rows
  beside three fd builds) and **report corpus sizes** with every table.
- **Benchmark optimization ladders commit-by-commit** — hexyl PR #173
  profiled first (flamegraph), then attached a before/after hyperfine table
  to each of three commits (1.23× → 1.67× → 3.69×). Marginal
  results belong in the record too: hexyl PR #24 (dropping a `str.repeat()`
  allocation) reported "1.01 ± 0.01 times faster" and was merged anyway —
  https://github.com/sharkdp/hexyl/pull/24 .
- **Publish the scripts and disclaim the machine** (fd: "one particular benchmark
  on one particular machine"; "We encourage everyone to try it out on their own") —
  https://github.com/sharkdp/fd#benchmark .
- **Startup/one-shot latency is a separate axis from throughput** and moves
  independently: bat's changelog records LTO at about 10% faster (v0.13.0), lazy
  theme loading at 25% faster startup (v0.19.0), and lazy syntax loading at ~75%
  faster on small files (v0.21.0). A CLI that wins throughput can lose UX on
  process latency — benchmark both when users launch the binary often.
  https://github.com/sharkdp/bat/blob/master/CHANGELOG.md

## Parity tests against the scalar oracle

The scalar/current implementation is the oracle. Test that the optimized
version agrees with it automatically, on random inputs:

```toml
[dev-dependencies]
proptest = "1"
```

```rust
use proptest::prelude::*;

proptest! {
    #[test]
    fn optimized_matches_scalar(
        len in 0..2000usize,
        seed in any::<u64>(),
        scale in prop_oneof![Just(1e-3f32), Just(1.0), Just(1e6)],
    ) {
        let data = pseudo_random_f32s(len, seed, scale);
        // Worst-case rounding for a float sum in any evaluation order: it
        // grows with length AND magnitude, so a fixed or sqrt(n) epsilon
        // breaks as soon as the inputs are rescaled.
        let sum_abs: f32 = data.iter().map(|x| x.abs()).sum();
        let tol = data.len() as f32 * f32::EPSILON * sum_abs;
        prop_assert!((kernel_scalar(&data) - kernel_simd(&data)).abs() <= tol);
    }
}
```

Measured on a chunked-8 vs scalar `f32` sum over 80,000 seed×length cases
per scale: a `1e-3·√n` tolerance passed at unit scale but failed 75,018
cases at ±1e6, while `n·ε·Σ|x|` failed none at 1e-3, 1 or 1e6. The bound
still catches real bugs: a kernel that dropped its tail was flagged at 1,644
of 1,750 non-multiple lengths.

What the test must cover — these are the bugs that actually happen:

- **Lengths not divisible by the lane count** (0, 1, LANES−1, LANES,
  LANES+1). Tail-handling bugs are the #1 SIMD bug; the `0..2000` range
  covers all residues mod 8/16/32, and tiny lengths should be hit explicitly.
- **Tolerance for floats, equality for ints.** Lane-tree summation and FMA
  round differently than scalar left-to-right, so `==` fails legitimately.
  Scale the tolerance to the kernel's own error bound: `n·ε·Σ|x|` is for
  sums; a dot product uses `Σ|aᵢ·bᵢ|` in place of `Σ|x|`. Integer kernels
  must match bit-for-bit — unless using `wrapping` ops, where the *scalar
  oracle* must also wrap.
- **Edge values**: `0.0`, `-0.0`, `f32::MIN/MAX`, `INFINITY`, `NaN`
  (compare `is_nan` on both sides — `NaN != NaN`), `u32::MAX` for overflow
  paths. Test these separately: an infinite `Σ|x|` makes the bound above
  meaningless.
- **Between-build-profile divergence**: debug builds panic on integer
  overflow; wrapping SIMD ops don't. Pick semantics explicitly in the oracle
  so parity holds in every profile you test.

**FMA note**: `f.mul_add(x, y)` computes `f*x + y` with one rounding;
scalar `f*x + y` rounds twice — expect last-ulp differences, covered by the
tolerance. Rust has **no automatic FMA contraction**: rustc under
`+avx2,+fma` emits separate `vmulps`+`vaddps` for `a[i]*b[i]+c[i]`. The
explicit routes to `vfmadd` are `mul_add` and, since 1.98,
`algebraic_mul`+`algebraic_add` (each measured at 6 `vfmadd` under
`+avx2,+fma`, and 5 `fmla` on aarch64). On baseline x86_64 without `+fma`,
`mul_add` calls libm `fmaf`. If downstream consumers need bit-exact
reproducibility (lockstep simulation, checkpoint hashing), document the
divergence.

## Counting allocations

To measure what a structure allocates, wrap the system allocator (compiled and
run; 1M `Vec<u64>` pushes counted 19 allocations, against 1 with `with_capacity`):

```rust
use std::alloc::{GlobalAlloc, Layout, System};
use std::sync::atomic::{AtomicUsize, Ordering::Relaxed};

struct Counting;
static ALLOCS: AtomicUsize = AtomicUsize::new(0);

unsafe impl GlobalAlloc for Counting {
    unsafe fn alloc(&self, l: Layout) -> *mut u8 {
        ALLOCS.fetch_add(1, Relaxed);
        unsafe { System.alloc(l) }
    }
    unsafe fn dealloc(&self, p: *mut u8, l: Layout) {
        unsafe { System.dealloc(p, l) }
    }
    unsafe fn realloc(&self, p: *mut u8, l: Layout, n: usize) -> *mut u8 {
        ALLOCS.fetch_add(1, Relaxed); // growth counts too
        unsafe { System.realloc(p, l, n) }
    }
}

#[global_allocator]
static GLOBAL: Counting = Counting;

fn main() {
    let before = ALLOCS.load(Relaxed);
    let mut v: Vec<u64> = Vec::new();
    for i in 0..1_000_000u64 {
        v.push(i);
    }
    println!("{} allocations, len {}", ALLOCS.load(Relaxed) - before, v.len());
}
```

For whole-program call-site profiles use DHAT or dhat-rs; divan's `AllocProfiler`
does this per benchmark.

## Profiling, per OS

**Which metric to profile first** (Nethercote's ranking from his rustc work):
(1) **instruction counts** (Cachegrind/Callgrind) — "much less variable than wall
times (e.g. ± 0.1% vs ± 3%)"; (2) allocations (DHAT); (3) ad-hoc frequency
profiling (his `counts` tool); (4) memory use; (5) LLVM IR lines
(cargo-llvm-lines, for compile time); (6) memcpys; (7) cycles **last** — they
"correlate strongly with instruction counts", and instruction counts are less
noisy. Meta-rule: "Every time I did a new type of profiling, I found new things to
improve."
https://web.archive.org/web/2023/https://blog.mozilla.org/nnethercote/2020/09/08/how-to-speed-up-the-rust-compiler-one-last-time/

**Linux**:
- `perf stat -e cache-references,cache-misses` — quick memory-bucket read.
- `perf mem record/report` — per-symbol memory levels. It needs hardware and
  kernel support: PEBS on Intel, IBS Op on AMD, SPE on Arm64.
- `perf c2c record` / `perf c2c report` — HITM analysis for false sharing,
  with per-offset Source:Line breakdowns. Default events
  ([perf-c2c docs](https://raw.githubusercontent.com/torvalds/linux/master/tools/perf/Documentation/perf-c2c.txt)):
  Intel `cpu/mem-loads,ldlat=30/P` + `cpu/mem-stores/P`; AMD `ibs_op//`, or
  `ibs_op/ldlat=30/` with latency support (**not supported on Zen 3**);
  Arm64 `arm_spe_0/ts_enable=1,pa_enable=1,load_filter=1,store_filter=1,min_latency=30/`.
  `--double-cl` groups by double cacheline for CPUs whose adjacent-line
  prefetch makes lines behave as doubled. Pair with `pahole` for struct
  layouts.

**macOS**:
- Instruments **CPU Counters** template (CPU Bottlenecks mode,
  [WWDC25 session 308](https://developer.apple.com/videos/play/wwdc2025/308/))
  via `xcrun xctrace record` — verified on Apple Silicon with
  `xcrun xctrace record --template 'CPU Counters' --time-limit 2s --all-processes --output cc.trace`
  (xctrace 27.0). A `--launch -- /usr/bin/yes` variant did not finish within
  60 s on a loaded machine; cause not investigated. The old `instruments`
  CLI is gone.
- **[mperf](https://github.com/tmcgilchrist/mperf)** — `perf stat`-like CLI;
  root-only, 2 fixed + 8 configurable counters via kpep plists, no SIP
  changes needed; **darwin-kperf** is the Rust-binding route. Both sit on
  Apple's private kperf frameworks, which can change in any macOS update.
- Apple Silicon has no user-space core pinning (`THREAD_AFFINITY_POLICY`
  returns `KERN_NOT_SUPPORTED=46`) — don't chase pinning on a Mac; see
  rust-parallel-cache for QoS classes.

**Any OS**:
- **Tracy** for span-level timelines of services (SpacetimeDB's production
  observability stack: Tracy + Prometheus + jemalloc pprof).

**Linux and Intel Macs only — Valgrind has no arm64 macOS port**
([platform list](https://valgrind.org/info/platforms.html)):
- `valgrind --tool=cachegrind --cache-sim=yes` for a cache simulation.
  `--cache-sim` defaults to `no`, so without it you get no cache statistics.
  Per the [manual](https://valgrind.org/docs/manual/cg-manual.html) it
  approximates an AMD Athlon from around 2002 and simulates with virtual
  addresses only. From Apple Silicon, run it in a Linux container or CI.

## CI perf gates: gate on confidence intervals, not means

A 2026 production post-mortem (0xItsss, vectorizing the Rust trading engine
Quince — https://habr.com/ru/articles/1064622/, in Russian) documents how
"Criterion lied to me by 120%": the CI run executed suites sequentially, so short
indicator benches ran on a CPU already thermally drifted from the
baseline's state — the gate reported +123% "regressions" between commits
that didn't touch the kernels, and re-running the suite in a clean process
flipped the verdict to −54% improvement *with the same binary*. Their gate
design, worth copying:

- Gate the **whole pipeline's confidence intervals**, not point means — a
  real regression moves the distribution; throttling drifts the mean.
- **Order suites deliberately and timestamp each one.** Run the
  latency-sensitive suite first, give every suite a marker, decide after
  each suite, and analyze only estimates recorded after that marker —
  benchmark ordering is part of the methodology, because Criterion warmup
  covers lazy init and cache/branch-predictor state but not the
  minutes-scale thermal/turbo drift.
- **Fail only when the whole CI confirms the regression**: gate on
  `lower_bound > threshold`, not `upper_bound`. Their old gate
  (upper_bound > 10%) failed a 9% point estimate with CI [5%, 20%] — you
  cannot statistically claim that regression exceeds 10%.
- **Per-class thresholds**, not one global 10%: kernels get a relative
  threshold *plus a minimum absolute delta* (20→23 ns won't fail;
  200→230 µs will), the full pipeline a p95/p99 latency budget,
  throughput an events/sec floor.
- Pin frequency/governor where the OS allows it (the sub-1ms AoC speedrun
  contest capped its machine at 3400 MHz with boost disabled —
  https://github.com/indiv0/aoc-fastest).
- Prefer instruction counts (Gungraun, below) for regression *gates*
  precisely because they are immune to frequency drift; keep wall-clock
  criterion for the *decision* benchmarks.

## Variance budget and regression gates (production evidence)

The shared lesson from Netflix, Dropbox, MongoDB, Firefox, lolbench, and
CodSpeed (all numbers vendor-reported): **buy variance first, gates second.** A threshold on a noisy runner is a random number
generator.

1. **Measure the runner's coefficient of variation before trusting any
   delta; target <5%.** Dropbox's Apogee went from 60% worst-case
   measurement variability to **<5%** with unglamorous fixes (headless mode,
   static test sharding, dedicated CPU/memory per VM, clock sync disabled,
   Spotlight excluded) before gating on ≥5% regressions. MongoDB's EC2 rig
   went 20–30% → <5% (EBS Provisioned IOPS — ephemeral SSD was "essentially
   the worst choice"; disabling CPU options stabilized both CPU- and
   I/O-heavy tests).
2. **Size the gate threshold to the measured CoV.** CodSpeed (vendor, their
   own product): GitHub-hosted runners show ~2.66% CoV → a 2% gate produces
   a **~45% false-positive rate**; their bare-metal runners at 0.56% CoV
   make the same 2% gate fire 0.04% of the time. Rule: gate threshold must
   be several × runner CoV, or buy quieter hardware.
3. **Aggregate to beat skew**: min-of-3 repeats (Netflix, which found the
   minimum the most effective at eliminating external noise); reject one outlier
   of five runs but keep graphing them (Dropbox); within a run, Netflix takes the
   max for memory (crash risk) and the median for responsiveness.
4. **Gate against rolling history, not static thresholds.** Netflix: fail
   when a datapoint is >4σ above the mean of the previous 40 runs, plus
   e-divisive changepoint detection over the last 100 runs for warnings —
   alerts dropped to ~10% of the static-threshold era while catching more
   real regressions. lolbench reports each nightly's distance from the
   historical mean in standard deviations, across ~350 benchmarks. Firefox's
   Perfherder: t-test with at least 12 points before and 12 after, keeping the
   point whose t-score beats its neighbors, so it blames the peak rather than the
   first to cross. MongoDB's reframe is the general principle: not "has performance
   changed more than 10% between two versions?" but "**which software changes
   altered performance?**" — a time-series changepoint question.
5. **Add canary benchmarks to detect platform drift.** MongoDB's canaries
   caught a 30% drop on 2018-01-04, during the Spectre/Meltdown news, and its
   recovery on Jan 13. They believe Amazon deployed and then undid a fix, but say
   it was never confirmed. The platform, not your commit, is sometimes the
   regression.
6. **Correlated noise cannot be averaged away.** Cloudflare's Workers CPU
   post-mortem: mixed server generations and noisy-neighbor memory-bandwidth
   contention keep a re-run on the same machines, so more iterations don't help
   — sample across hosts. Also measure **CPU time, not wall-clock latency**, when
   the scheduler queues CPU-bound requests behind each other (their case: an
   external benchmark showed up to 3.5× and was not really measuring CPU time).
7. **Deterministic proxies escape noise entirely**: instruction counts via
   Cachegrind (Iai, now Gungraun) are repeatable for a given binary+inputs, so a
   single run suffices (motivation: cloud wall-time "differences of as much as
   50% are common" with identical code). Caveat: instruction count estimates the
   quantity of interest, it is not the quantity — keep wall-time criterion
   for decisions. And remember **a single binary is one code-layout sample**:
   Stabilizer (ASPLOS'13) randomizes code/stack/heap layout at runtime to
   make layout luck Gaussian, and found **−O3 vs −O2 statistically
   indistinguishable from noise on SPEC CPU2006** — the standing caution
   against trusting modest before/after deltas from a single build: use
   layout randomization or multiple distinct builds before believing them.

Sources: https://dropbox.tech/infrastructure/keeping-sync-fast-with-automated-performance-regression-detectio ;
https://web.archive.org/web/20220525114223/https://netflixtechblog.com/fixing-performance-regressions-before-they-happen-eab2602b86fe ;
https://www.mongodb.com/company/blog/engineering/reducing-variability-performance-tests-ec2-setup-key-results ;
https://www.mongodb.com/company/blog/engineering/using-change-point-detection-find-performance-regressions ;
https://github.com/mozilla/treeherder/blob/master/treeherder/perfalert/perfalert/__init__.py ;
https://codspeed.io/blog/benchmarks-in-ci-without-noise ; https://blog.anp.lol/rust/2018/09/29/lolbench/ ;
https://bheisler.github.io/post/criterion-rs-0-3-4/ ; http://plasma.cs.umass.edu/emery/stabilizer ;
https://blog.cloudflare.com/unpacking-cloudflare-workers-cpu-performance-benchmarks/

## Validate microbenchmarks against production

Two production bookends for how far a microbenchmark result travels:

- **The good case — predict then verify (Cloudflare trie-hard)**: a
  header-stripping hot path was optimized 3.65 → 0.93 µs in criterion, the
  predicted production CPU share computed from the ratio (0.43%), and then
  verified by statistical stack-trace sampling in production (0.34%
  measured, down from 1.71%). Predict-from-micro → verify-by-sampling is the
  loop to copy.
- **The bad case — Sentry Symbolicator**: a community benchmark
  (getsentry/symbolicator#1334, third-party, wrk) measured release 2,685.8
  req/s → +LTO 3,106.2 (+15.7%) → +PGO 3,644.6 → +BOLT 3,897.9 (+45.1%
  cumulative); Sentry then shipped the 1CGU+LTO rung in production and saw **no
  visible CPU reduction** ("at least a tiny dent in the graphs but there was
  nothing"). Sentry gave no cause. A wrk run lacks production's queueing, IO waits,
  and mixed traffic, so its ratio doesn't transfer on its own.
- **The staged-rollout pattern (Cloudflare DNS cache)**: production
  validation via per-instance p90/p99 resident memory read at **steady-state
  plateaus, not post-restart dips**, across a staged rollout with one or
  more optimizations per release.

So: a microbenchmark green-lights an *investigation*, never a *conclusion*;
the conclusion needs production telemetry (CPU% by sampling, resident memory
at steady state, p99 latency under real traffic mix).

Sources: https://blog.cloudflare.com/pingora-saving-compute-1-percent-at-a-time/ ;
https://github.com/getsentry/symbolicator/issues/1334 ;
https://blog.cloudflare.com/dns-cache-memory-optimization-1111/

## The rustc-perf fence — significance from each benchmark's own history

The Rust project's CI benchmarking of the compiler itself is a large
open-recipe implementation of the above (read from the rustc-perf source):

- **Per-benchmark adaptive fence**: a change is "significant" only if it
  exceeds `Q3 + 3×IQR` computed over that benchmark×metric's sorted
  historical adjacent-run percent deltas — with a 0.2% default threshold
  when no history exists. Not a global "3% = regression" constant.
- **Noise control**: `perf stat` with instructions as the triage metric *because*
  it is deterministic; ASLR disabled via `setarch -R`; **P-core pinning via taskset
  on hybrid CPUs** — the collector's own comment: "The instruction count info for
  E-cores is often incomplete, and a substantial chunk of events is lost"
  (collector/src/compile/execute/mod.rs); 3 iterations for release artifacts.
- **Codegen changes it caught at ecosystem scale** (triage logs):
  [rust#160745](https://github.com/rust-lang/rust/pull/160745), dropping LLVM
  `noalias` from FnOnce closure captures, was named as a cause of +0.4% mean
  instructions across 94 primary benchmarks (the revert,
  [#162361](https://github.com/rust-lang/rust/pull/162361), gave −0.3% across 85);
  LLVM upgrades diverge by metric (LLVM 16,
  [#107224](https://github.com/rust-lang/rust/pull/107224): instructions +1.2% mean
  on 63 benchmarks while cycles mostly improved — reverted, then relanded); and two
  std/compiler vectorization fixes measured ecosystem-wide:
  [`to_lowercase` autovectorization](https://github.com/rust-lang/rust/pull/123778)
  (−0.3% mean on 21 primary benchmarks) and a
  [vectorizer-friendly bitset rewrite](https://github.com/rust-lang/rust/pull/153640)
  (−1.4% mean on 4). Lesson for user codebases: instruction-count gates catch
  codegen regressions wall-clock cannot, and the per-benchmark fence exists
  precisely because "improves the mean" is not "improves your workload".
- Sources: https://github.com/rust-lang/rustc-perf/blob/master/docs/comparison-analysis.md
  (fence design); collector/src/compile/execute/mod.rs (metrics, P-core
  pinning); triage logs under https://github.com/rust-lang/rustc-perf/tree/master/triage .

## Instruction counts and CI perf gates

Wall-clock benchmarks are noisy; gates need something deterministic:

- **[Gungraun](https://github.com/gungraun/gungraun)** (the 0.17.0 rename of
  iai-callgrind; current 0.20.0, MSRV 1.88) — instruction-count benchmarks
  with tiny variance. `iai-callgrind` itself stops at 0.16.1 (2025-07); see
  the [migration guide](https://gungraun.github.io/gungraun/latest/html/migration/iai-callgrind-to-gungraun.html).
  Its default Callgrind mode needs Valgrind, so on Apple Silicon the gate
  runs in Linux CI or a container. SpacetimeDB still depends on its own fork
  under the old name (`crates/bench/Cargo.toml` →
  clockworklabs/iai-callgrind, now archived) specifically for low-variance
  regression detection, alongside criterion microbenches that are always
  measured *against an in-tree SQLite baseline* — relative to a reference
  implementation, never absolute.
  - **Determinism**: its docs say counts are "repeatable to 7 or more significant
    digits", while wall-clock times are "scarcely repeatable beyond one significant
    digit", and they recommend that "in the CI and for performance regression
    checks, you shouldn't use `Criterion-rs` or other wall-clock time based
    benchmarks at all", while still running wall-clock for user-perceived decisions
    ([comparison](https://github.com/gungraun/gungraun/blob/main/docs/src/comparison/criterion.md)).
  - **Regression gates as first-class syntax**: soft %-limits and hard absolute
    limits per event, such as `--callgrind-limits='ir=5%'` or `'@all=10%,ir=5%'`; a
    regression exits with **code 3**
    ([docs](https://github.com/gungraun/gungraun/blob/main/docs/src/regressions.md)).
    Environment variables are cleared before library benchmarks by default.
  - **Two honest caveats**: Callgrind's cycle estimate "merely correlates" to
    wall-clock (use perf for real cycles), and adding a benchmark case can affect
    the other benchmarks, usually not significantly, so isolate cases that must be
    comparable.
- **CI perf gate shape**: median-of-N on a fixed scenario with a hard
  ceiling. SpacetimeDB's gate (`crates/index-scan-gate/src/main.rs`):
  the median of 31 runs of each index-scan reducer must stay below 100 µs.
- **Track vectorization itself in CI**: grep cargo-show-asm output for the
  vector instructions you depend on — the asm is the ground truth and needs
  no special build. Remarks work too, but only on a single-CGU or `lto=off`
  build (see the delivery caveat in `references/codegen-tooling.md`). Grep
  because the vectorizer's complexity cap can move between compiler versions:
  what vectorizes today may not "in a year from now" (Shnatsel,
  [The state of SIMD in Rust in 2025](https://shnatsel.medium.com/the-state-of-simd-in-rust-in-2025-32c263e5f53d)).
- **Validate load tests against Little's Law** (concurrency = throughput ×
  latency). SpacetimeDB's methodology does exactly this; it is how you
  catch rigs that inflate throughput by hiding latency — giving competitors
  40-deep pipelining left their throughput essentially unchanged while p50
  rose (Bun + Postgres: 10,730 → 10,184 TPS, 5.66 → 250 ms; vendor numbers).

## The PGO measurement loop

PGO needs a *representative* workload, which is a measurement-design
problem before it is a tooling one. With cargo-pgo 0.3.0 (verified end to
end on macOS arm64, rustc 1.99.1):

1. `cargo pgo info` — confirms `llvm-profdata` is found;
   `rustup component add llvm-tools` supplies a version that matches rustc.
2. `cargo pgo build` — builds instrumented, at
   `target/<host-triple>/release/<bin>`.
3. Run the representative workload(s) against that binary. Profiles land in
   `target/pgo-profiles/`; no environment variable is needed.
4. `cargo pgo optimize` — merges profiles and rebuilds with
   `-Cprofile-use`.

Caveat: in `.cargo/config.toml` put rustflags under `[target.<triple>]`, not
`[build]`, or cargo-pgo overrides *your* flags (cargo-pgo README, #49;
measured: a `[build]` `--cfg` vanished under `cargo pgo build`, the
`[target.<triple>]` one survived). Raw-flag route and its traps, and the BOLT
workflow with its Linux-only constraint: `references/codegen-tooling.md`.

## Inspection quickstart (full detail: references/codegen-tooling.md)

- `cargo asm --rust <target>` (cargo-show-asm) — per-function asm with
  Rust source interleaved; works on stable.
- Remarks (`-C remark=loop-vectorize`) explain *why* a loop did or did not
  vectorize. A default `cargo build --release` prints **none**, because
  multi-CGU builds go through thin-local LTO. Add
  `CARGO_PROFILE_RELEASE_CODEGEN_UNITS=1` or `CARGO_PROFILE_RELEASE_LTO=off`;
  filter per pass, because `remark=all` drowns the signal in
  size-info/regalloc noise.
- Read the asm, not just the remark: the f32 dot-product probe's remark
  reported "vectorized" for the multiply part while all 21 adds stayed
  scalar — zero `fmla.4s`.
