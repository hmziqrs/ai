# False sharing — measurements, padding, detection

The complete record behind the SKILL.md rules of thumb. All numbers are
**[measured]** on the research host (Apple M3 Max, macOS 27) across six
sessions: the original session, two later re-runs, the first audit's
from-scratch reproduction (crossbeam-utils 0.8.23), a
skill-writing verification run on 2026-09-29 (aligned packed probe, sums
asserted), and an audit run on 2026-11-05 on rustc 1.99.1 (aligned packed
probe, three interleaved best-of-3 rounds, sums not asserted). The benchmark
shape: 4 threads × 20M atomic `fetch_add` increments each, best-of-3.

## The measurements, and what is and isn't reproducible

| Layout (ns/op) | Session 1 | Sessions 2–3 | First audit (18 runs) | 2026-09-29 | 2026-11-05 |
|---|---|---|---|---|---|
| 4 counters packed in one line | 48.8 | 36.7–37.1 | **8.0–8.5** | **6.21** | **7.88–8.46** |
| `#[repr(align(64))]` | 3.4–3.9 | 2.7 | **0.59–0.73** | — | **1.16–2.13** |
| `#[repr(align(128))]` | 3.4–3.9 | 2.7 | **0.47–0.50** | — | **1.06–1.57** |
| `CachePadded` (128 B on aarch64) | 3.4–3.9 | 2.7 | **0.47–0.50** | **0.49** | **1.05–1.18** |

**The absolute figures are NOT reproducible across sessions** — same machine,
3–8× spread on the packed case (machine load / QoS placement / thermal state
undetermined; the original session's benchmark source was not preserved).
The ratio holds only to an order of magnitude: packed vs per-line is **~7–18×
across six sessions on one M3 Max**. The first audit measured 16.6–17.5× across 18
runs and 2026-09-29 measured 12.7×. The latest run, 2026-11-05 on rustc 1.99.1,
measured 7.0–7.5×, because per-line counters sat near 1.1 ns/op while packed
held near 8 (cause undetermined).

Corollaries:

- Teach and test the **ratio** with its range, never an absolute ns/op. A
  "packed counter = 8 ns" claim is a session artifact.
- Compare before/after variants **in the same session, interleaved**.
- An earlier "64 B == 128 B identical" claim (two sessions showed 2.7 == 2.7)
  was withdrawn in the first audit: align(64) was ~20–25% slower than align(128)
  (0.59–0.73 vs 0.48–0.50), and on 2026-11-05 a noisy 4–67% slower per round.
  Current best statement: **64 B separation removes ~87–98% of the penalty on
  this part; 128 B is measurably at least as good and is the portable
  default.**

## Why 128 B as the default

- `crossbeam_utils::CachePadded` pads to 128 B on x86-64/aarch64/powerpc64 and
  256 B on s390x (32 B on arm/mips/sparc/hexagon, 16 B on m68k, 64 B
  elsewhere). Its source gives per-arch reasons: on x86-64, **Intel's spatial
  prefetcher pulls line pairs**; on aarch64, the "big" cores of big.LITTLE
  have 128 B lines. Crossbeam itself describes the size as "just a reasonable
  guess and is not guaranteed" [sourced].
- This M3 Max reports `hw.cachelinesize = 128`, yet 64 B separation already
  removes most of the penalty. A 64 B coherency sector would explain that, but
  it is an inference rather than a documented fact, and a property of *this
  part*, not a portable one.

## Benchmark-harness pitfalls (how to not fool yourself)

1. **The straddle hazard [measured].** An *unaligned* packed counter array can
   straddle a cache-line boundary, splitting the contention across two lines
   and **understating the penalty ~2–4×** (2.1–3.8 vs 8.0–8.5 ns/op before
   forcing alignment). Force `#[repr(align(128))]` on the packed probe too —
   the "bad" variant must be bad on purpose, not by accident of placement.
   (The 2026-09-29 and 2026-11-05 harnesses both used this aligned probe.)
2. **Verify the sums.** Read the counters back after the join and assert the
   total — **80,000,000** for the 4×20M shape here. A harness that sums values
   its own threads return proves nothing about the counters. (A 240,000,000
   total cited elsewhere belongs to a distinct cache-probe program, not this
   benchmark.)
3. **Best-of-3 minimum, not mean**, per layout, interleaved in one session on a
   quiet machine. Compare ratios from that session only.

## Ordering is not a lever here (M3)

For a contended `fetch_add`, memory ordering does not change the bottleneck:
the cache line still has to move. Emitted code on rustc 1.99.1:

| Target | `Relaxed` | `AcqRel` / `SeqCst` |
|---|---|---|
| x86_64 | `lock xadd` | `lock xadd` (identical) |
| aarch64-apple-darwin (LSE in baseline) | `ldadd` | `ldaddal` |
| aarch64-unknown-linux-gnu without `+lse` | `__aarch64_ldadd8_relax` | `__aarch64_ldadd8_acq_rel` |

So switching orderings to "fix" a slow shared counter cannot help on x86_64 at
all. On M3, `Relaxed` vs `SeqCst` measured **8.28 vs 8.45** and **7.9–8.5 vs
8.6–8.9 ns/op [measured]** in the contended packed case: 2–10%, against a ~7–18×
layout penalty. Layout is the lever. Ordering does change plain loads and
stores (x86_64 `SeqCst` store is `xchg` vs `mov`; aarch64 `ldar`/`stlr` vs
`ldr`/`str`), so measure those separately.

## Kernel-doc guidance [sourced]

From the kernel's own false-sharing page
(docs.kernel.org/kernel-hacking/false-sharing.html):

- Separate hot globals into dedicated cache lines.
- Group fields written at the same time into the same line (that sharing is
  fine — it's *independent writers* per line that hurts), and separate
  frequently read fields from frequently written ones.
- Use per-cpu (in our context: per-thread/per-shard) counters, combined
  occasionally, instead of one shared counter.
- Replace a write with a read where possible, especially in loops.

The page also says false sharing does not always need mitigating, so confirm
it on a real workload first.

## Detection on Linux: `perf c2c` [sourced]

```sh
perf c2c record -- ./bench
perf c2c report --stdio
```

`perf c2c` does HITM (hit-modified) analysis with per-offset Source:Line
breakdowns of the contended cachelines. Default events by vendor, per
perf-c2c(1):

| Vendor | Events | Notes |
|---|---|---|
| Intel | `cpu/mem-loads,ldlat=30/P` + `cpu/mem-stores/P` | Load-latency and precise-store events (PEBS) |
| AMD | `ibs_op//`, or `ibs_op/ldlat=30/` with latency support | IBS Op; **not supported on Zen 3** |
| Arm64 | `arm_spe_0/ts_enable=1,pa_enable=1,load_filter=1,store_filter=1,min_latency=30/` | SPE; reports default to peer mode, not HITM |

- `--double-cl` groups detection at double-cacheline granularity, for hunting
  adjacent-cacheline-prefetch effects.
- Pair with `pahole` on the binary to see actual struct layouts/padding.
- Caveat: this class of memory sampling needs the PMU feature above (PEBS on
  Intel, IBS on AMD, SPE on Arm) — not available on every machine.

On macOS there is no `perf c2c` equivalent; detect empirically — if padding
hot counters changes throughput by >2×, you had sharing (the measured effect
here is ~7–18×).

## The fix, in one place

Compiled and run on rustc 1.99.1, edition 2024 (2026-11-05):

```rust
use crossbeam_utils::CachePadded;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::Arc;
use std::thread;

// BAD — all four counters in one 128 B line on Apple Silicon:
// struct S { c: [AtomicU64; 4] }

// GOOD — independent writers get independent lines:
#[derive(Default)]
struct S {
    c0: CachePadded<AtomicU64>,
    c1: CachePadded<AtomicU64>,
    c2: CachePadded<AtomicU64>,
    c3: CachePadded<AtomicU64>,
}

fn main() {
    let s = Arc::new(S::default());
    let handles: Vec<_> = (0..4u64)
        .map(|i| {
            let s = s.clone();
            thread::spawn(move || {
                let counter = match i {
                    0 => &s.c0, 1 => &s.c1, 2 => &s.c2, _ => &s.c3,
                };
                for _ in 0..20_000_000 {
                    counter.fetch_add(1, Ordering::Relaxed);
                }
            })
        })
        .collect();
    for h in handles {
        h.join().unwrap();
    }
    // Pitfall 2: read the counters back, so a broken harness fails here.
    let total: u64 = [&s.c0, &s.c1, &s.c2, &s.c3]
        .iter()
        .map(|c| c.load(Ordering::Relaxed))
        .sum();
    assert_eq!(total, 80_000_000);
}
```
