---
name: rust-parallel-cache
description: Thread- and memory-level parallelism for Rust. Use when the user says "parallelize this with rayon", "why doesn't adding threads help", "my rayon pool is slow", "pin these worker threads to cores", "false sharing", "NUMA/first-touch/mbind", "cache-friendly layout/blocking/tiling", "keep this off the E-cores / QoS", "jemalloc vs mimalloc", "why is RSS above the live heap (THP)", "dashmap vs papaya", "which hasher", "hazard pointers/EBR", "lock-free ring buffer", "crossbeam vs kanal vs flume", "loom or shuttle", or asks about CPU affinity, atomics scaling, work-stealing vs pinned shards, Apple Silicon QoS/E-core steering, cache eviction/admission policy (LRU/SIEVE/W-TinyLFU), allocator/RSS tuning, or per-entry cache-memory accounting. Does NOT fire on thread-per-core or single-writer service architecture and runtime choice (rust-fast-architecture), SIMD crate picks (rust-simd-crates), writing/diagnosing vector kernels (rust-simd-kernels), or profiling/triage with no lever chosen (rust-superopt).
---

# Parallel & Cache-Friendly Rust — rayon, affinity, false sharing, NUMA

Make threading actually scale: pick the right parallel shape, keep hot data on
the right cores and on private cache lines, and know what each OS will and will
not let you do. This is where the remaining multipliers live after single-core
work is done.

## Scope and routing

This skill owns **thread/memory-level parallelism**: rayon pools, work-stealing
vs pinned shards, false sharing, cache blocking/tiling, NUMA first-touch,
P/E-core steering, and channel choice (crossbeam/kanal/flume).

Hand off instead of covering here:

| If the ask is… | Route to |
|---|---|
| "Make this faster" with no lever chosen; Amdahl/compute-vs-memory-vs-IO triage; benchmark discipline; PGO/BOLT | `rust-superopt` |
| Swap in an accelerated crate (SIMD JSON/hashing/…) | `rust-simd-crates` |
| "Why didn't my loop vectorize"; hand-writing SIMD kernels | `rust-simd-kernels` |
| Frozen key set / static perfect hash (MPHF, phf), roaring or Elias-Fano compact sets — the **mutable** hasher/map choice stays here | `rust-succinct-structures` |
| Thread-per-core **service design**, single-writer vs MVCC, sharding a service, glommio/compio/tokio runtime choice, group commit | `rust-fast-architecture` |

The boundary with `rust-fast-architecture`: that skill decides *whether* a
service should be share-nothing; this skill supplies the *mechanics* (pinning,
topology, deques, line padding) once the decision is made.

## Provenance labels used throughout

- **[measured]** — measured on the research host: Apple M3 Max, macOS 27,
  16 cores (12 P + 4 E), rustc 1.98.1–1.99.1. Topology re-verified live on
  this machine 2026-11-05 (see `references/topology.md`).
- **[sourced]** — from man pages, kernel docs, or vendor specs; no Linux host
  was available in any research session, so Linux/NUMA specifics are
  documentation-sourced, not locally measured.
- **[vendor]/[author]/[community]** — vendor-, author- or community-measured, not
  independently reproduced. **[3p]** — independent third party.

Never teach an absolute ns/op as a machine fact — only ratio ranges survived
re-measurement across sessions.

## Step 0 — "Why doesn't adding threads help?" diagnosis

Run these checks in order; each one maps to a section below.

1. **Serial fraction.** If 30% of the runtime is serial, 100 cores cap you at
   ~3.3× (Amdahl). Profile first; if the bottleneck is not threading-level,
   route to `rust-superopt` for triage.
2. **False sharing / contended atomics.** A multithreaded counter that is
   *slower* than its serial version is the classic signature — packed counters
   cost **~7–18× [measured, six sessions on one M3 Max]** vs one per line
   (§ False sharing).
3. **Oversubscription.** More threads than cores means migration and
   scheduling overhead. `rayon` defaults to one worker per logical CPU unless
   `RAYON_NUM_THREADS` is set; nested/extra pools fight each other.
4. **Memory bandwidth saturation.** Once every core streams from RAM, more
   cores add contention, not bandwidth. Check with `perf stat -e
   cache-references,cache-misses` [sourced] or Instruments CPU Counters.
5. **Migration / locality.** Unpinned threads bounce between cores and lose
   L1/L2 state on every migration — pin (Linux) or shard by cluster
   (Apple Silicon) (§ Affinity).
6. **E-core placement [Apple Silicon].** BACKGROUND QoS *can* land CPU-bound
   threads on E-cores — measured slowdowns span **~1–17× across sessions and
   thread contexts** — but it is not a per-thread guarantee: two measurement
   sessions found a readback-confirmed BACKGROUND *worker* running at full
   P-core speed while the main thread still demoted. Check QoS **and verify
   with timing**, not just thread count (§ Affinity).
7. **Per-item work too small.** Parallel-task overhead swamps sub-microsecond
   items; batch per task (also the point where SIMD within an item matters —
   route to `rust-simd-kernels`).

## Choose the parallel shape: work-stealing vs pinned shards vs hybrid

| Shape | Use when | Costs / cautions |
|---|---|---|
| **Work-stealing pool** (rayon; Cilk-origin) | Irregular task sizes, data-parallel maps, one-off parallelization | Tasks can migrate → cold caches on hot per-worker state; steal overhead |
| **Pinned shards** (share-nothing per core) | Steady per-item load, hot per-shard state, tail-latency SLOs | Unbalanced workloads can underutilize cores (monoio's documented caveat [sourced]); needs affinity support from the OS |
| **Hybrid** — per-core `crossbeam-deque` `Worker`s + one global `Injector` for spillover; `sharded-slab` for sharded concurrent storage | Shards with occasionally unbalanced load | Some steal overhead, but only when it pays |

Reasons, not just preferences:

- **Pinning avoids cache invalidation on migration** — `sched_setaffinity(2)`
  keeps a thread's hot L1/L2 resident [sourced]. That is the whole argument
  for shards: Seastar (one application thread per core, explicit message
  passing instead of shared memory) and glommio (`Placement::Fixed(0)` "will
  now never leave CPU 0") are built on it [sourced].
- **Work-stealing wins on skew.** When item cost varies wildly, a fixed shard
  assignment leaves fast workers idle; a stealing pool self-balances.
- **The tail-latency advantage of sharding+locality is repeatedly reproduced**
  [sourced: 2026 benchmark literature, see rust-fast-architecture's § on
  Iggy/PulseBeam]; the 2020-era claim that work-stealing must *lose* is not a
  general law.
- Whole-service runtime choices (compio vs Tokio `LocalRuntime` vs
  morsel-driven) belong to `rust-fast-architecture`; the mechanics here require
  none of the glommio-lineage runtimes.

## rayon essentials

Standard composition: `par_iter()` across independent items, per-item inner work optimized separately.

```rust
use rayon::prelude::*;

data.par_chunks(BLOCK).for_each(|chunk| process(chunk));
```

Pool configuration that matters:

```rust
// Verified to compile and run on rayon 1.12.0 / rayon-core 1.13.0
// (2026-11-05: pool built, computed correctly, pin call returned false on
// macOS as expected). On Linux this pins worker i to cores[i].
let cores = core_affinity::get_core_ids().unwrap();
let pool = rayon::ThreadPoolBuilder::new()
    .num_threads(cores.len())        // explicit, so idx always fits `cores`
    .start_handler(move |idx| {
        core_affinity::set_for_current(cores[idx]); // runs on each worker at start
    })
    .exit_handler(|_idx| { /* matching cleanup, if any */ })
    .build()
    .unwrap();
```

- `start_handler(|idx| …)` receives the **worker index** — use it to pin and
  to initialize per-worker state on the worker itself (NUMA first-touch, see
  `references/numa-pinning.md`).
- `spawn_handler` gives full control over thread creation (name, stack size,
  scoped init) and is a **safe** fn on rayon-core 1.13.0 — the signature is
  `spawn_handler(|thread| …)` with `FnMut(ThreadBuilder) -> io::Result<()>`;
  the closure spawns an OS thread that calls the safe `ThreadBuilder::run()`
  (compiled and run from 100% safe code). It is still more machinery than
  `start_handler` — prefer `start_handler` unless you need spawn-time parameters.
- `num_threads(0)` (rayon's default) selects the count automatically:
  `RAYON_NUM_THREADS` if set, otherwise one worker per logical CPU.
- Build scoped pools per workload; `build_global()` is for a process-wide
  default — pick deliberately.

**"My rayon pool is slow" — usual causes, in checking order:** oversubscription
(extra pools, or threads inside the work); false sharing on per-worker
counters/accumulators; work items too small (batch them); memory bandwidth
saturation; unpinned workers bouncing between NUMA nodes or P/E clusters;
recursive `par_iter` causing fork-join overhead where `rayon::join` with a
serial base case belongs (§ Tiling).

## Warm-thread scheduling economics

Thread wake-ups are a measurable cost floor, not free (bevy 0.14's executor
work, vendor-measured): a wake-up "can take up to 30us if the cache for the
thread is cold". Two rules that follow:

- **Schedule follow-up work on the already-awake thread.** Bevy runs the
  multithreaded executor at the *end* of each system task so it executes on
  a thread that is already hot — 1–3× fewer context switches per schedule
  run, ~30 µs saved per schedule. The rayon analog: prefer continuing work
  inside the current task (sequential composition) over spawning a new
  task that must wake a worker; steal only when the work genuinely
  parallelizes.
- **Merge micro-tasks below the wake-cost floor.** Bevy combined 20+
  per-event-type update systems into one, cutting the First schedule from
  **140 µs to 25 µs** — spawning/waking tasks for sub-30 µs units of work
  costs more than the work. Batch per-task items so per-task cost stays
  comfortably above wake+dispatch overhead.
  https://github.com/bevyengine/bevy-website/blob/main/release-content/0.14/release-notes/11906_Run_the_multithreaded_executor_at_the_end_of_each_system_t.md

From Alexey Milovidov's ClickHouse deck *How to Move Bytes Around*
(engineer-reported; published under `2026-fosdem-memcpy`, title slide dated
2021-07-31). Two evidence bases — keep them straight:

- **One machine, 42,000 measurements** (22 variant ids × 8 sizes × 5 thread
  counts × 5 distributions × 10 runs): non-temporal stores speed up large
  copies ~1.5× but the deck calls them useless in production; a self-tuning
  memcpy (runtime-timed variant selection) *won the microbenchmark and did
  nothing on real queries*: multithreaded memcpy hits the memory-bandwidth
  limit, so it runs random variants and hurts the instruction cache.
- **Runs on other machines** (AWS m5–m7i, Ivy Bridge to Sapphire Rapids, Rome to
  Genoa): the deck says performance strongly depends on data distribution, load
  and CPU model, and its stated result is **"there's no single best memcpy"**.

So before hand-rolling a copy path, check whether you are memory-bound
(Step 0 #4) — where no copy kernel can help. Alignment trick worth
stealing: copy the first vector unaligned, then adjust so the main loop's
*stores* (not loads) are aligned.
https://presentations.clickhouse.com/2026-fosdem-memcpy/

## False sharing — rules of thumb

The rule: **never let two independently-written hot objects share a cache
line.** The penalty is **~7–18× across six sessions on one M3 Max [measured;
the latest run, 2026-11-05 on rustc 1.99.1, measured 7.0–7.5×]** for four
packed atomic counters vs one per line. Teach the *ratio range*, never an
absolute ns/op — packed counters measured 48.8 → 36.7–37.1 → 8.0–8.5 → 6.21 →
7.88–8.46 ns/op across sessions on the *same machine*.

Fix pattern:

```rust
use crossbeam_utils::CachePadded;
use std::sync::atomic::AtomicU64;

// BAD:  a: [AtomicU64; 4]  — all four in one 128 B line on Apple Silicon
// GOOD: pad each hot counter
pub struct Counters {
    pub hits:   CachePadded<AtomicU64>,   // crossbeam pads to 128 B on
    pub misses: CachePadded<AtomicU64>,   // x86_64/aarch64/ppc64, 256 B on s390x
}
// Equivalent without a dependency:
#[repr(align(128))]
pub struct Padded(AtomicU64);
```

- Pad to **128 B / `CachePadded` as the portable default** — 128 B is at least
  as good everywhere measured and is correct for Intel's line-pair spatial
  prefetcher. `crossbeam` itself calls its padding size "just a reasonable
  guess and is not guaranteed" [sourced].
- 64 B separation removed **~87–98%** of the penalty on the M3 Max [measured],
  but align(64) measured slower than align(128) in the first audit and the
  2026-11-05 run (earlier sessions had shown them equal) — use 128.
- Ordering is **not** a lever for a contended `fetch_add`: x86_64 emits the
  identical `lock xadd` at `Relaxed`, `AcqRel`, and `SeqCst` [verified asm], and
  M3's LSE `ldadd` vs `ldaddal` differ only 2–10% (8.28 vs 8.45 and 7.9–8.5 vs
  8.6–8.9 ns/op [measured]). Layout is the lever.
- Kernel-doc guidance [sourced]: separate hot globals into dedicated lines,
  group fields written together, use per-cpu/per-thread counters and combine.

Detection and benchmark harness pitfalls (straddle hazard, `perf c2c` event
table): `references/false-sharing.md`.

## Cache-friendly layout: blocking and tiling

Cache-aware tiling keeps reused panels resident (Lam/Rothberg/Wolf 1991);
cache-oblivious divide-and-conquer (Frigo et al.) avoids explicit cache-size
parameters; empirical studies found **hybrids — explicit tiling at the
recursion base — work best** [sourced]. The Rust shape:

```rust
/// Recursive cache-oblivious matmul: parallel `rayon::join` splits over rows
/// at the top, serial tiled kernel at the base. c += a·b, row-major; a has
/// c.len()/n rows, b is n×n. (Compiles as-is; verified bitwise-identical to
/// a naive i-k-j reference at n=400/512/1000.)
fn matmul(a: &[f32], b: &[f32], c: &mut [f32], n: usize) {
    const ROW_BLOCK: usize = 128; // rows per serial base case
    if c.len() <= ROW_BLOCK * n {
        let m = c.len() / n;
        const T: usize = 64; // tile edge — pick so one T-wide panel set
                             // fits the shared cache level (references/topology.md)
        for i in 0..m {
            for k0 in (0..n).step_by(T) {
                let ke = (k0 + T).min(n);
                for j0 in (0..n).step_by(T) {
                    let je = (j0 + T).min(n);
                    for k in k0..ke {
                        let aik = a[i * n + k];
                        for j in j0..je {
                            c[i * n + j] += aik * b[k * n + j];
                        }
                    }
                }
            }
        }
    } else {
        let half = (c.len() / n / 2) * n;
        let (a_top, a_bot) = a.split_at(half);
        let (c_top, c_bot) = c.split_at_mut(half);
        rayon::join(|| matmul(a_top, b, c_top, n),
                    || matmul(a_bot, b, c_bot, n));
    }
}
```

- Size tiles so one working set fits the **shared** level the threads share
  (per-cluster L2 on Apple Silicon, L3/CCX on AMD — read the real hierarchy
  from `references/topology.md`, don't assume a flat "L3").
- `rayon::join` with a serial base case fits better than recursive `par_iter`
  here: the base case amortizes fork-join overhead (reasoned, not benchmarked).
- Keep layout changes (SoA, chunking, alignment) ahead of prefetch guesses —
  hardware prefetchers already handle linear scans (§ Prefetch).
- **SoA vs AoS is also a set-aliasing decision**, not just a stride decision:
  on Intel's 32 KiB, 8-way L1d with 64 B lines (512 lines / 64 sets), **9 hot
  arrays spaced exactly 4 KiB (a page) apart conflict-miss** — they map to the
  same sets regardless of size (Peter Cordes, https://stackoverflow.com/a/40169187).
  Two consequences: (1) pad or offset same-sized parallel arrays so their
  base addresses land in different sets; (2) when a struct is consumed by a
  SIMD kernel, prefer the hybrid layout — **SoA in SIMD-vector-sized
  groups** (e.g. `[[f32x8-worth of x][f32x8-worth of y]…]`) — which keeps
  AoS-ish locality while giving the kernel full vectors ("the SoA benefit
  is mostly from SIMD" — same answer). And never store complex/interleaved
  re/im pairs for a multiply kernel: split them so one load fills a vector
  (chtz, https://stackoverflow.com/a/45401182 — interleaved complex forces
  a shuffle per multiply).

## Affinity and OS behavior

### Linux [sourced — docs-verified, not measured here]

- `core_affinity::set_for_current(CoreId)` → `sched_setaffinity(2)`: real
  pinning, inherited per-thread. Verified pattern for rayon above.
- NUMA default policy is **first-touch**: memory lands on the node of the CPU
  that first *writes* the page — so the thread that will own data should
  allocate and initialize it. `mbind`/`set_mempolicy` semantics, the raw
  syscall route (libc has no wrappers), `taskset`/`numactl`, and the `hwlocality`
  memory-binding API: `references/numa-pinning.md`.
- Interleave memory only for pure-bandwidth streaming (effective ~1 MB+);
  check `/sys/devices/system/node/node*/numastat` [sourced].

### Apple Silicon [measured]

- **There is no user-space core pinning.** `core_affinity::set_for_current`
  returns `false` for every thread (main, workers, rayon workers), and
  `thread_policy_set(THREAD_AFFINITY_POLICY)` returns
  **KERN_NOT_SUPPORTED (46)** by direct call (re-verified 2026-11-05). The SDK
  itself calls the affinity policy "experimental… a hint to the scheduler". Do
  not build a design that depends on pinning here.
- **QoS classes are the primary P/E steering mechanism — but how strongly they
  bite is context- and session-dependent (measured record below).**
  On current `libc` call it directly (verified 2026-11-05 on 0.2.191, rc=0):

  ```rust
  let rc = unsafe {
      libc::pthread_set_qos_class_self_np(
          libc::qos_class_t::QOS_CLASS_USER_INTERACTIVE, 0)
  };
  ```

  If your pinned `libc` predates the binding — or you want no dependency —
  declare it yourself (compiles on editions 2021 and 2024, runs identically;
  values from macOS SDK `<sys/qos.h>`):

  ```rust
  mod qos {
      // Values from macOS SDK sys/qos.h (verified 2026-11-05).
      pub const USER_INTERACTIVE: u32 = 0x21;
      pub const USER_INITIATED:  u32 = 0x19;
      pub const DEFAULT:         u32 = 0x15;
      pub const UTILITY:         u32 = 0x11;
      pub const BACKGROUND:      u32 = 0x09;

      unsafe extern "C" {
          pub fn pthread_set_qos_class_self_np(class: u32, priority: i32) -> i32;
          // Read back the class of any thread — confirms the setter took
          // (NOT the core placement; see measured record below):
          pub fn pthread_get_qos_class_np(
              thread: *mut core::ffi::c_void, class: *mut u32,
              priority: *mut i32) -> i32;
          pub fn pthread_self() -> *mut core::ffi::c_void;
      }
  }
  // In the worker thread (priority 0 = unspecified within class):
  unsafe { qos::pthread_set_qos_class_self_np(qos::USER_INTERACTIVE, 0) };
  ```

  **Measured record — BACKGROUND vs USER_INTERACTIVE on fixed integer work,
  four sessions, multiple thread contexts:**

  | Session | Context | BACKGROUND slowdown |
  |---|---|---|
  | Original research | calling thread | ~2.4× (72–83 ms vs ~31 ms) |
  | First audit | **main thread** | 2.2× (722 vs 325 ms) |
  | First audit | **spawned worker**, class 0x09 confirmed by readback | **~1.0× — no demotion** (also ~1.0× at 8 and 16 threads) |
  | First audit | whole process (`taskpolicy -b`) | ~3× |
  | 2026-09-29 verify | main thread | 5.6× (285–295 vs 51–52 ms) |
  | 2026-09-29 verify | spawned worker, readback 0x09 | 3.1–3.3× (261–276 vs 82–84 ms) |
  | 2026-09-29 verify | 8-thread pool / 16-thread pool | 3.4–4.6× / 6.6× |
  | 2026-11-05 (rustc 1.99.1) | main thread | ~14–17× (21759 vs 1290–1534 ms) |
  | 2026-11-05 | spawned worker, readback 0x09 | **~1.05× — no demotion** (1328 vs 1258 ms) |
  | 2026-11-05 | 8 concurrent workers | up to ~5×, staggered (BG done at 1437–6941 ms; UI 1193–1522 ms) |

  The direction is real (BACKGROUND *can* put CPU-bound work on E-cores) but
  the per-thread guarantee is not: a lone spawned worker ran at P-core speed
  despite confirmed class 0x09 in two sessions, while the 2026-09-29 session
  demoted every context, and the main-thread slowdown alone spans 2.2–17×.
  Practical stance: **set the class you want, read it
  back, and confirm placement with timing in your own process state** —
  never assume a BACKGROUND worker is on an E-core, and never assume an
  interactive worker is immune to ambient process-level policy
  (`taskpolicy -b` demoted everything ~3×). Raising
  BACKGROUND→USER_INTERACTIVE succeeds (rc=0).

  Crates: `gdt-cpus` 0.2606.1 (reads `hw.perflevelN`, hybrid P/E aware; its pin
  call fails here, so skip it gracefully), `qos-threads` 0.1.3 (RAII
  `with_qos`), `eco-mode` 0.0.1 (`setpriority` with `PRIO_DARWIN_BG`, not QoS;
  29 downloads — inspect before adopting).
- **Size shards per cluster, not per chip.** The 12 P-cores form **two
  clusters of 6** (`hw.perflevel0.cpusperl2 = 6`), each with a private 16 MiB
  L2 — a 12-shard pool spans two private L2 domains (32 MB total), and any
  shard-shared structure larger than 16 MiB spills. Details and the full
  measured hierarchy: `references/topology.md`.

## Prefetch

Hardware prefetchers handle linear scans; **software prefetch earns its keep
for irregular-but-predictable accesses** — pointer chasing, hash-probe
chains, indirection — and too much prefetching causes evictions [sourced].

Rust-specific gotchas (compile-verified on rustc 1.99.1):

- `_mm_prefetch::<_MM_HINT_T0>(p)` (also `T1`/`T2`/`NTA`/`ET0`) is *declared*
  safe and stable since 1.27, but it carries `#[target_feature(enable="sse")]`
  — calling it from ordinary safe code **does not compile** (E0133). Wrap in
  `unsafe {}` or a `#[target_feature]` fn of your own.
- `core::intrinsics::prefetch` **no longer exists** — split into
  `prefetch_read_data`/`prefetch_write_data`/`prefetch_read_instruction`/
  `prefetch_write_instruction` (nightly-only; they emit real `prfm`), and
  nightly also has `core::hint::prefetch_read`/`prefetch_write` (#146941). On
  stable aarch64, PRFM needs inline asm:
  `core::arch::asm!("prfm pldl1keep, [{}]", in(reg) ptr)`; nightly aarch64 also
  has `core::arch::aarch64::_prefetch::<RW, LOCALITY>` behind
  `stdarch_aarch64_prefetch` (#117217).

## Measuring caches and sharing

- **Linux** [sourced]: `perf stat -e cache-references,cache-misses`;
  `perf mem record/report` for per-symbol memory levels (needs PEBS on Intel,
  IBS on AMD, or SPE on Arm — not available everywhere); `perf c2c` for false
  sharing (see false-sharing reference).
- **macOS** [measured available on this host]: Instruments **CPU Counters**
  template (CPU Bottlenecks mode, WWDC25 session 308) via
  `xcrun xctrace record` — works on Apple Silicon (a 3 s trace was recorded
  on this host); the old `instruments` CLI is gone. Raw PMU access needs root and
  the event database in `/usr/share/kpep/` (ibireme's `kpc_demo.c` gist shows
  it, 2 fixed + 6 or 8 configurable counters on ARM64).
  [mperf](https://github.com/tmcgilchrist/mperf) wraps it as a `perf stat`-like
  CLI; `darwin-kperf` is the Rust-binding route, experimental because Apple's kperf frameworks are private.
- **Linux and Intel Macs** (Valgrind has no upstream arm64 macOS port):
  `valgrind --tool=cachegrind --cache-sim=yes` — honest caveat: it approximates
  "an AMD Athlon CPU circa 2002" and uses virtual addresses only.

Always re-measure after any change in this skill: the false-sharing numbers
are proof that absolutes drift between sessions even on identical hardware —
compare before/after in the *same* session, ratio-style.

## Eviction, allocators, and cache-memory accounting

Three decision areas from production reports — full evidence and recipes in
`references/cache-eviction-allocators.md` (all numbers vendor-/author-reported,
sources inline):

- **Eviction policy is a choice, not a default**: SIEVE (one FIFO + visited
  bit, no promotion on hit → no read-path churn; ≤21 lines to swap for LRU,
  >2× throughput vs optimized LRU at 16 threads; no ghost cache — fine for
  larger-than-cache scans, weak on small/block-cache scan workloads) is the
  lazy upgrade; W-TinyLFU (sketch + admission window + 80%-capped SLRU) for
  Zipf traffic; moka's TinyLFU (v0.7.0) *dropped at 6M entries* on the ARC-DS1
  database trace in its wiki's simulator run; 2-random ≈ LRU, edging it on the
  largest simulated CPU caches (independent).
- **The allocator is a speed-vs-RSS dial that scales with allocation churn**:
  glibc pins RSS under bursty async loads and page-faults after frees
  (`HashMap::with_capacity` matters far more than `Vec::with_capacity`);
  jemalloc's `background_thread:true` purges unused pages between bursts on its
  decay timers — but check the system-wide THP setting before profiling
  "phantom" RSS (it is a system setting: `thp:madvise` is not a valid jemalloc
  option [measured]): THP `always` +
  jemalloc held one service at 358 MB RSS over a 52 MB live heap, and
  switching the system to `madvise` cut it to 87 MB with zero code changes
  (diagnose with `smaps_rollup`: Rss vs AnonHugePages); mimalloc wins raw
  multithreaded speed (wasmtime musl-static, pwy.io ~10%) but lost to jemalloc on
  one LSM engine (TidesDB's own TPC-C: ~75.1k vs ~42.7k NOPM) and
  strands memory on quiet threads; **one allocator per process** (LD_PRELOAD
  for C libraries, verify
  with `nm`); arenas skip drop glue (`into_bump_slice` leaked a std Vec in
  Meilisearch for ~1.5 years).
- **Measure per-entry cache memory like Cloudflare did**: a counting
  `GlobalAlloc` wrapper + paired throughput/latency benchmarks + staged
  rollout p90/p99 resident memory read at steady-state plateaus; ring sizing
  from CV = √((N−1)/(Nk+1)) instead of 160 hashes/server.

## Concurrent maps, channels, reclamation, lock-free validation

- **Channel choice** [measured, rustc 1.98.1, directional]:
  bounded tight-loop pipeline → **crossbeam-channel** or std `sync_channel`
  (5.7–6.4 ns/msg SPSC u64; crossbeam won every multi-producer cell);
  **never kanal in that regime** — its one-mutex VecDeque measured 52–587
  ns/msg, unstable, 3–90× behind. Unbounded SPSC → kanal's one clear win
  (5.5–36 ns). Unbounded ≥24-B messages with real work between sends → kanal
  beats flume/std; vs crossbeam host-dependent (~3× ahead in a forum bench [3p];
  1.2× behind a 4-producer replica [measured]). flume's default `Mutex` costs
  ~2.1–2.2× its `features=["spin"]` build on contended MPMC — pick flume for
  sync/async interop, not throughput. Always
  `black_box` the received value in channel benches.
- Concurrent maps (conc-map-bench, author-run, M1 Pro @10 threads):
  write-heavy/mixed → **scc** or **dashmap** (the default; 63.9 Mops/s read-heavy
  vs 3.2 for locked CHashMap, ~20×); read-heavy/latency-sensitive → **papaya**
  (not in that dataset; its own benchmarks, author-run); avoid flurry under load
  (maintainer-advised) and contrie (dormant). **The hasher rivals the map**: std→ahash lifted SccMap +42% in
  the same suite — choose map and hasher together.
- Reclamation: traverse-heavy → crossbeam-epoch EBR (`pin` ≈ 7 ns);
  long-lived guards → hazard pointers (haphazard, dormant — thin in Rust);
  latency-predictable readers → hyaline (**seize**, papaya's choice).
  Read-mostly without unsafe: **seqlock** (Copy types only), **arc-swap**
  (`load` borrows — no refcount traffic), **left-right**/evmap (single
  writer, oplog replay, wait-free reads, deterministic ops, ~2× memory).
- SPSC ring ladder [author, C++]: mutex 12M ops/s → lock-free with aligned
  indices 35M → acquire/release 108M → peer-index caching 305M ops/s (25×);
  own-index loads Relaxed; power-of-two capacity; `perf stat -e cache-misses`
  shows the peer-index cache working.
- Validate: **loom** = exhaustive but not sound (no load-buffering; SeqCst
  modeled as AcqRel → false alarms); **shuttle** = randomized/PCT at scale;
  miri/TSan in CI for unsafe seams.
Full detail: `references/concurrent-maps-lockfree.md` and `references/channels.md`. Sources: https://github.com/xacrimon/conc-map-bench ; https://ibraheem.ca/posts/designing-papaya/ ; https://github.com/crossbeam-rs/crossbeam/issues/221 ; https://david.alvarezrosa.com/posts/optimizing-a-lock-free-ring-buffer/ ; https://github.com/tokio-rs/loom ; https://github.com/awslabs/shuttle ; https://users.rust-lang.org/t/simple-and-fast-channel-too-good-to-be-true/104036

## Reference files

| File | Read when |
|---|---|
| `references/topology.md` | You need the real cache/cluster hierarchy (M3 Max measured table, Zen 4 CCX vs Intel mesh/SNC), how to query it per OS, and which topology crate to use |
| `references/numa-pinning.md` | Pinning threads (Linux mechanics, rayon pattern internals), NUMA first-touch/mbind semantics, raw-syscall route, hwlocality memory binding, THP/Redis latency case |
| `references/false-sharing.md` | You need the full measurement record, the benchmark-harness straddle hazard, padding rationale, or `perf c2c` detection with the per-vendor event table |
| `references/cache-eviction-allocators.md` | Choosing an eviction/admission policy (SIEVE / W-TinyLFU / TinyLFU / S3-FIFO / 2-random), the read/write concurrency recipe (striped ring buffers), the allocator decision table + tunables (glibc mmap threshold, jemalloc decay, mimalloc stranding, arena hazards, THP always-vs-madvise), the per-entry allocation-accounting harness, consistent-hash ring sizing, the cold/warm mtime cache split |
| `references/concurrent-maps-lockfree.md` | Choosing a concurrent map (papaya/scc/dashmap shootout) and hasher (SipHash/Fx/ahash/foldhash/rapidhash/nohash tree with reserve discipline), reclamation schemes (EBR vs hazard pointers vs hyaline/seize), read-mostly structures (seqlock/arc-swap/left-right/evmap), the SPSC ring-buffer optimization ladder, and loom-vs-shuttle validation |
| `references/channels.md` | Choosing an MPSC/SPSC channel (the crossbeam/kanal/flume/std decision table by topology, boundedness, message size, and work-between-sends), the flume `spin` feature A/B, Arc-refcount contention economics, actor-framework costs, crossbeam-deque/Chase-Lev mechanics, JoinSet-vs-TaskTracker-vs-moro, buffer-passing reads for zero-copy pipelines, the MAP_SHARED inter-process caveat |
