---
name: rust-fast-architecture
description: Architecture-level speed for whole Rust services. Use when the user says "thread-per-core", "share-nothing" or "sharded service design", "single-writer vs MVCC vs sharding", "how does SpacetimeDB/TigerBeetle go so fast", "reduce lock contention", "group commit" or "write-behind logging", "colocate compute with data", "glommio vs monoio vs compio vs tokio", "tokio is slow" or "wake storm", "rkyv vs Arrow vs capnp vs postcard", "should I JIT or runtime-specialize this", or asks to design a low-latency high-throughput service. Covers contention math, single-writer actors, lock downgrade at commit, write-behind group commit, adaptive linger, pooling, deterministic simulation testing, the 2026 async-runtime chooser with Tokio tuning, parse-vs-zero-copy formats for embedded data, and JIT rules. NOT for rayon/pinning/NUMA/false-sharing mechanics (rust-parallel-cache), SIMD crate picks (rust-simd-crates), hand-written vector kernels (rust-simd-kernels), unclear-lever profiling/PGO work (rust-superopt routes here), the wire stack such as hyper/tonic/h2, reqwest vs ureq, and protobuf/CBOR/msgpack (rust-service-comms), or embedded storage engines (rust-embedded-storage).
---

# Rust Fast Architecture — service-level speed

Whole-service throughput ceilings are set by architecture, not instruction tuning.
The strongest public Rust evidence: SpacetimeDB Standalone reaches ~300k TPS on
one 24-vCPU Intel 14900K with **no first-party SIMD and no io_uring** (grepped at
commit `620838f`: no `core::arch`, `std::arch`, `std::simd`, or `target_feature` in
its Rust crates; SIMD arrives only through dependencies such as `memchr` and
`blake3`). The vendor names the biggest single cause itself: running server logic
inside the database process, which removes the server↔database round trip. The
rest comes from single-writer actors, a paged in-memory store whose fixed-layout
rows serialize as memcpys, write-behind group commit, and pooling. TigerBeetle
takes the same shape further: one thread per replica, no dynamic allocation after
startup, batching instead of intra-replica parallelism.

This skill turns those systems into a decision framework. It was built from a
research report that is not installed with this skill, then re-verified on
2026-11-05 against SpacetimeDB commit `620838f` (v2.14.1), the vendors' own posts,
Tokio 1.54.1 source, and crates.io. Measured TPS figures are **vendor-published,
not independently reproduced**, and single-blog migration numbers (Iggy,
PulseBeam) are labeled as such where they appear.

Labels used below: `[vendor]` and `[author]` are reported by the company or author behind
the system, `[3p]` is measured by a third party, and `[source]` is read in the project's own
source or docs at the version named nearby.

## When to use this skill

The frontmatter description carries the full trigger set: the architecture core, Tokio
failure modes, parse-vs-zero-copy formats for embedded data, and JIT. Wire-stack tuning and
storage engines have their own skills, listed below.

Route instead of overlapping:
- **Unclear lever, "make my Rust faster", profiling, PGO/BOLT, release-profile
  hygiene** → `rust-superopt` (it routes architecture questions back here).
- **Adopting a SIMD-accelerated crate** → `rust-simd-crates`.
- **Hand-writing or debugging vector kernels** → `rust-simd-kernels`.
- **Rayon pools, thread pinning mechanics, NUMA/first-touch, false sharing,
  cache blocking, E-core/QoS steering, concurrent-map choice (dashmap vs
  papaya vs scc), hasher selection, lock-free reclamation, loom/shuttle
  validation** → `rust-parallel-cache`. This skill
  says *when* to pin and partition cores; that skill says *how*.
- **Wire-stack questions** — hyper/tonic/h2 tuning, reqwest vs ureq, prost
  vs rust-protobuf, CBOR vs msgpack, connection pools, router/middleware
  costs → `rust-service-comms`.
- **Embedded storage engine picks and tuning** — fjall vs redb vs LMDB vs
  SQLite, fsync/durability, LSM levels → `rust-embedded-storage`.

## Step 0 — Do the contention math before changing anything

The ceiling on a contended key is `1 / critical-section-length` (SpacetimeDB's
published reasoning, ["Ok, but does it scale?"](https://spacetimedb.com/blog/how-does-spacetime-scale),
2026-09-03):

- A ~3 µs single-core critical section admits **~300,000 TPS** on a hot key (the
  exact reciprocal is ~333k; the post rounds down).
- A ~1 ms distributed critical section admits **~1,000 TPS**, which the post
  frames as the single-threaded option being 300× more "scalable" on that key.
- With just **1% contending transactions** and 1 ms commits, *any* horizontally
  scalable cluster is capped at `(1/1ms)/1% = 100,000 TPS` **regardless of core
  count**.
- Their corollaries: horizontal scalability is "primarily a property of the
  workload"; a cluster beats a single core on throughput only with no contention
  **and** spend above ~$3,600/month (on the post's own overhead model).

So first measure where the lock actually is and how long it is held. If the
answer is "a coarse lock held for microseconds", the fix is architectural
(below), not finer-grained locking. If the workload has essentially no shared
hot keys, stop — sharding buys little and costs operational complexity.

## The central decision: single-writer vs MVCC/parallel vs sharding

**Single-writer per shard** (SpacetimeDB's choice): each database is an actor on
its own OS thread driving a Tokio `LocalSet`, all state behind one
`Arc<RwLock<CommittedState>>`. They *built* early MVCC-based parallel
execution, measured it, and **removed it** — single-threaded execution "flat
out outperformed"; they estimate the detour cost over $1m. Lesson: fine-grained
concurrency machinery (MVCC, lock striping) often costs more than it returns
once the critical section is already microsecond-scale. (They plan to bring MVCC
back for one narrow job: letting transactions proceed while a synchronous
distributed transaction waits on the network. Execution stays single-threaded.)

**Sharding / share-nothing across shards**: splits the contention math by key.
Wins when the workload partitions naturally and tail latency matters — the
tail-latency advantage of sharding+locality recurs across the 2026 case studies
below. Iggy's caveat from practice: pure shared-nothing with `RefCell`-owned state
**failed** (borrows held across `.await` panic at runtime); their working shape is
a hybrid they call "shared something": shared metadata behind left-right and
DashMap over a sharded data plane, with mimalloc.

**Parallel/morsel-driven** (do NOT shard) when the workload is analytical:
Justin Jaffray's ["The death of thread per core"](https://buttondown.com/jaffray/archive/the-death-of-thread-per-core/)
(2025-10-20), drawing on the Morsel-Driven Parallelism paper, argues that skew at
high core counts, I/O that has outpaced CPU, and multitenant elasticity favor
dynamic scheduling over fixed partitioning for query engines. DuckDB, Umbra, and
CedarDB are the usual examples (the research report's list, not named in the
post). A [2026 tokio/smol/glommio benchmark](https://c410-f3r.github.io/thoughts/work-stealing-vs-executor-per-thread-evaluating-different-http-server-workloads-with-tokio-smol-and-glommio/)
(c410-f3r, 90 scenarios, Ryzen 9 5900X, k6) calls its own results inconclusive —
so the 2020-era claim that work-stealing must lose is not a general law.

The mechanics, from [Leis et al., SIGMOD 2014](https://db.in.tum.de/~leis/papers/morsels.pdf)
and [DuckDB's parallel aggregation post](https://duckdb.org/2022/03/07/aggregate-hashtable.html):

- **Morsels of about 100,000 tuples**, which the paper says it "experimentally determined"
  as a tradeoff between elasticity, load balancing, and maintenance overhead.
- **No dispatcher thread.** The dispatcher is a lock-free data structure whose code runs on
  the work-requesting worker thread, so it needs no core of its own.
- **NUMA-aware assignment, with preemption only at morsel boundaries.** A core asks for its
  next morsel from its own storage area and steals from another core only when local work
  runs out.
- **Partitioned aggregation.** DuckDB's threads build local hash tables and begin radix
  partitioning only once a thread's table exceeds 10,000 rows. Partitions are then assigned
  to workers, and "all worker threads can independently merge the hash tables within their
  respective partitions".

**Net 2026 verdict**: thread-per-core thrives in new latency-critical systems
and lost in analytical engines. Take the *architecture*, not the runtime brand.

## The transferable techniques

Each is stated as guidance. File:line evidence for every SpacetimeDB claim is in
`references/spacetimedb-case-study.md`; technique 12 cites its own source.

1. **One lock + a microsecond critical section beats fine-grained MVCC under
   contention.** Serialize writers on one lock, but keep the section tiny.
   At commit, do **early lock release via downgrade**: enqueue durability work
   *while still holding the write lock*, then downgrade write→read. Subscription
   evaluation then sees exactly the committed state alongside other readers. The
   next writer still waits for that read guard, so keep evaluation short
   (`MutTxId::commit_downgrade_and_then`, `RelationalDB::commit_tx_downgrade`).
2. **Never hold the hot lock across I/O.** Write-behind **group commit**: the
   commit path enqueues a closure on a **bounded** async channel inside the
   critical section and returns; a background actor drains everything queued with
   `recv_many`, builds and writes the batch on `spawn_blocking`, issues **one
   `flush_and_sync` per batch**, and publishes the durable offset on a `watch`
   channel for waiters (`durability/src/imp/local.rs:269-345`). Two details make
   this safe to copy: the enqueue is `send_blocking`, so a full queue stalls
   writers instead of growing without bound; and by default results and acks are
   held until the durable offset passes them, so write-behind does not mean losing
   acknowledged writes. Amortize fsync across many commits, never the reverse.
3. **Partition cores by thread class, and pin only above a threshold.**
   `CoreReservations::default()` takes 2 IRQ cores off the top, then gives 1/8 of
   the rest to databases, 4/8 to tokio workers, and 1/8 to rayon, each rounded up;
   leftovers become Tokio's blocking cores on Linux (`startup.rs:195-264`). Pinning
   engages only when ≥10 cores **and** the non-default `core-pinning` feature is on
   (`startup.rs:331-343`); nothing in the repo's build config enables it, so whether
   the published benchmark pinned is unconfirmed. Pinning is non-macOS
   (Linux/Windows/BSD — `util/thread_scheduling.rs:7-18`); macOS has no user-space
   core pinning. Databases round-robin onto cores, several per core when needed,
   with **live migration** for load balancing: when a database stops,
   `LoadBalanceOnDropGuard` moves a thread from the round-robin boundary core onto
   the freed one. For the pinning mechanics themselves, use `rust-parallel-cache`.
4. **Keep async/fibers off the fast path.** SpacetimeDB runs reducers on a
   *synchronous* wasmtime engine so the main lane avoids fiber overhead; the
   async engine is reserved for genuinely suspending operations. Fiber stacks
   (2 MiB) are pooled in a crossbeam ArrayQueue rather than allocated per call.
   Same principle in ordinary services: a plain function call through owned
   state beats an `.await` through a generic runtime on the hot path.
5. **Precompute layouts, then memcpy.** For row types with a fixed BSATN length, a
   `StaticLayout` computed once per row type reduces wire-format conversion to a
   short run of `copy_from_slice` calls that skip padding; the module's example,
   `(u64, u64, u32, u64)`, takes two (`static_layout.rs:1-23`). Variable-length
   columns and sums with unequal variant sizes take the general path. BSATN encodes
   primitives as fixed-width little-endian, strings with a length prefix, and
   carries **no field names**. Where a layout applies, serialization stops being a
   parser and becomes a copy.
6. **Adaptive linger on worker queues.** Their broadcast path uses an
   `AdaptiveUnboundedReceiver` with a 25 µs baseline linger that doubles to
   200 µs while work keeps arriving — batch under load, stay snappy when idle.
7. **Pool hot-path allocations; use an arena-of-pages store.** 64 KiB pages
   with O(1) freelists; a page pool whose code default is 128 pages (8 MiB — the CLI
   help says 8 GiB and a doc comment says 1 page; follow the code); 4 KiB
   `BytesMut` builders pooled with a cap; **jemalloc** as global allocator on
   non-MSVC targets, with profiling built in but off until enabled, sampling every
   512 KiB when on. The aim: per-request malloc/free stays out of the tail.
8. **Identity-hash integer keys + SmallVec.** hashbrown+ahash maps with
   `nohash_hasher` (identity hashing — skip hashing when the key *is* the
   hash) and SmallVec everywhere to keep small collections off the heap.
9. **Determinism as an architectural lever.** No I/O, clocks, or randomness
   inside handlers → retries and replication become replay, and
   **deterministic simulation testing** (`crates/dst` at SpacetimeDB; a stated
   reason, alongside simplicity, for TigerBeetle's single-threaded I/O loop) makes
   concurrency bugs reproducible in CI instead of rare in production.
10. **Measure the way they do.** Instruction-count benchmarks (their iai-callgrind
    fork; the upstream project is now Gungraun)
    for low-variance regression detection; a CI perf gate (the median of 31 runs of
    each index-scan reducer must stay under 100 µs); benchmark reasoning via
    Little's Law; microbenches against an in-tree SQLite baseline; Tracy, Prometheus,
    and jemalloc pprof wired into the server. (Details in the reference file.)
11. **Scale by explicit shard boundaries, not transparent distribution — and
    colocate compute with data.** Eliminating the server→database round trip
    turns a best-case ~200 µs network hop into ~100 ns in-process calls, a 2000×
    gap; the vendor calls this the most significant reason for its numbers. Make the
    shard key an explicit API contract; transparent distributed hash-maps reimport
    the contention and the round trips.
12. **Share by cloning the handle, not by reading under the lock.** When a shared
    registry must be readable from many threads, hold the lock only long enough to
    `Arc::clone` the resource, then read the data outside the critical section.
    [wgpu's "arcanization"](https://gfx-rs.github.io/2023/11/24/arcanization.html) did this
    to its resource Hub, which let Bevy's early testing encode shadow passes in parallel with
    main passes for a 45% frame-time reduction on the bistro scene ("Without arcanization,
    lock contention is too high to significantly improve performance", vendor-reported). It
    is the cheaper-handle-copy sibling of technique 1's early-release downgrade.

Fanout addendum: when many subscribers read the same query, **refcount-share
one encoded update buffer** across them and reclaim it only when the last
client is done (`BsatnRowListBuilderPool::try_put`) instead of encoding per
client.

## Async-runtime chooser (2026 status)

The pattern won; most of the flagship io_uring runtimes stopped shipping. Current
state (checked 2026-11-05):

| Runtime | Status | Use it when |
|---|---|---|
| **Tokio** 1.54 (multi-threaded, work-stealing) | The default | General services with mixed workloads, no shard-affinity requirement |
| **Tokio `LocalRuntime`, one per thread** | Stable since Tokio 1.51.0 (2026-04-03); before that it needed `--cfg tokio_unstable`. PulseBeam's choice. Documented as incompatible with `LocalSet`, so never combine them | Thread-per-core sharding **without adopting an exotic runtime** — take the architecture, not the brand |
| **Tokio current-thread runtime + `LocalSet`, one per thread** | Stable, not deprecated | The same shape on Tokio older than 1.51 |
| **Dedicated thread + `LocalSet` on a shared runtime `Handle`** | What SpacetimeDB actually does: one thread per database, several may share a core, with I/O and timers on the shared runtime | Per-tenant actors where shard count does not equal core count |
| **compio** 0.19.2 (2026-08-18; 0.20.0-beta.1 out) | The most-adopted actively shipping completion-based (io_uring-style) thread-per-core runtime; boxes each I/O request per Iggy | io_uring feature parity and file/fsync-heavy paths at scale |
| **kimojio** 0.19.0 (2026-10-26) | Azure's Linux-only io_uring thread-per-core runtime; ships regularly, little public adoption yet (~750 recent downloads vs compio's ~410k) | Evaluate against compio if you are Linux-only; not a default |
| **glommio** | Dormant at DataDog (crates.io still 0.9.0, 2024-03-25; last commit 2025-04-21). The fork at github.com/glommio/glommio is active (commits through 2026-10-24) with no `glommio` release; `glommio-ng` 0.12.0 (2026-09-02) is a third party's self-described stopgap republish | Only if you can depend on the fork's git repo or accept the stopgap |
| **monoio** 0.2.4 (2024-08-20) / **tokio-uring** 0.5.0 (2024-05-27) | No release in 2+ years. monoio still takes occasional commits (last 2026-10-15); tokio-uring's last commit is 2025-07-07 | Avoid for new designs |
| **Tokio's `io-uring` feature** | Unstable: needs `--cfg tokio_unstable` plus the `io-uring` feature, Linux only; covers parts of `tokio::fs` (read, write, rename, `try_exists`, `File`) | Watch it — it targets the blocking-pool file I/O that drove Iggy off Tokio; not for production defaults |
| **Morsel-driven query engine** (DuckDB/Umbra/CedarDB shape) | The analytical world's answer | CPU-bound query processing with skew and elasticity — do NOT shard |

Minimal per-shard shape (compiled and run on rustc 1.99.1 with Tokio 1.54.1 and only
the `rt` feature, no `--cfg`; add `net` and `time` as needed):

```rust
use std::rc::Rc;
use tokio::runtime::{Builder, LocalOptions};

fn main() {
    let shards: Vec<_> = (0..2u32)
        .map(|shard| {
            std::thread::spawn(move || {
                // Pin this thread here if the design calls for it (rust-parallel-cache).
                let rt = Builder::new_current_thread()
                    .enable_all()
                    .build_local(LocalOptions::default())
                    .unwrap();
                rt.block_on(async move {
                    let state = Rc::new(shard); // !Send state owned by this shard
                    let s = state.clone();
                    tokio::task::spawn_local(async move { *s + 1 }).await.unwrap()
                })
            })
        })
        .collect();
    let out: Vec<u32> = shards.into_iter().map(|h| h.join().unwrap()).collect();
    assert_eq!(out, [1, 2]);
}
```

On Tokio older than 1.51, use `Builder::new_current_thread().enable_all().build()`
and `LocalSet::new().block_on(&rt, fut)`; the structure is otherwise the same (also
compile-tested).

Evidence behind the table:
- **[Iggy (Apache)](https://iggy.apache.org/blogs/2026/02/27/thread-per-core-io_uring/)**
  evaluated and picked compio over monoio (behind on io_uring feature parity, slower
  development) and glommio (effectively unmaintained, and too opinionated for them).
  Single-vendor numbers, 2026-02-27, Tokio v0.5.0 vs thread-per-core v0.7.0: P9999
  **34 ms → 6.51 ms** at 8 producers × 8 streams / 20 GB, with throughput unchanged;
  in fsync mode at 16 × 16 / 40 GB, 843 → 992 MB/s (+18%) with P95 −45%. Root
  motivation: tokio's blocking-pool file I/O didn't scale — if you don't have their
  file-I/O shape, don't assume their result transfers.
- **[PulseBeam](https://pulsebeam.dev/blog/moving-to-thread-per-core)** (2026-07-10,
  single-vendor) moved a Rust WebRTC SFU to thread-per-core using **Tokio
  `LocalRuntime` per thread** — explicitly *not* glommio/monoio/compio, "to avoid
  spending time chasing bugs at the async runtime level", while conceding it is not
  the ideal fit: P99.99 **70→10 ms**, +25% capacity. This is the shape of the thesis
  in 2026.
- **[c410-f3r](https://c410-f3r.github.io/thoughts/work-stealing-vs-executor-per-thread-evaluating-different-http-server-workloads-with-tokio-smol-and-glommio/)**
  (2026, Tokio 1.53.1, smol 2.0.2, glommio 0.9.0; Ryzen 9 5900X, k6): results called
  inconclusive; io_uring via glommio did not strictly beat epoll, and Tokio
  work-stealing showed unexplained anomalies at 8 and 12 threads. The same post reports
  that moving his WTX from default Tokio to one executor per thread took it from ~8×
  below the leader to first in HttpArena's WebSocket echo test, which he attributes to
  balanced workloads. Single-host, single-author, and he wrote WTX; treat as "runtime
  choice is workload-empirical", not a ranking.

Practical chooser:
1. Greenfield latency-critical service, natural shard key → Tokio ≥1.51 with one
   `LocalRuntime` per pinned shard thread (PulseBeam's shape). Boring runtime, fast
   architecture.
2. File-I/O/fsync-bound at scale, io_uring wanted → compio (the option with published
   production evidence); evaluate kimojio if Linux-only.
3. Analytical / CPU-bound query engine → morsel-driven parallelism, not
   thread-per-core.
4. Everything else / no measured tail-latency problem → plain Tokio; revisit
   only when the contention math (Step 0) says a shared hot path is the
   ceiling.

### Tokio tuning and failure modes

Numbers that discipline the chooser above. `[source]` here means Tokio 1.54.1 source or docs,
and unlabeled figures are the named authors' own reports. Links are at the end of this section.

- **Task economics**: an async task switch costs ~0.2 µs and a task ~0.4 KiB, against ~1.7 µs
  and ~20 KiB for an OS thread [3p, jimblandy's context-switch suite]. Tokio's tutorial says a
  task needs "a single allocation and 64 bytes". The switching advantage disappears when the
  switch is caused by I/O readiness (both converge on 1.7 µs) or when that microbenchmark is
  pinned to one core: cheap *tasks*, not cheap *blocking*. Anti-pattern [3p, forum post, M1,
  timed with `time`]: spawning a task per recursive call over unbounded channels took ~6.6 s
  for fibo(29) with `join!` (millions of live tasks) and ~0.5 s with sequential `.await`s (one
  or two live tasks).
- **Between `.await`s, ≤10–100 µs of work** (Alice Ryhl's rule). CPU → rayon; short sync I/O →
  `spawn_blocking` (default cap 512 threads [source]); forever-tasks → a dedicated
  `std::thread`. `block_in_place` panics on current-thread runtimes; `Runtime::block_on` panics
  inside async [source].
- **Coop budget is 128 ops/tick** (`Budget::initial()` [source]; Tokio's post says the number
  "felt good"). Combinators that re-implement scheduling fight it: `FuturesUnordered` + budget
  was *quadratic* until futures 0.3.19 capped iteration at 32 per poll (ScyllaDB post-mortem).
  The same post-mortem traced its driver's 2× CPU against C++-backed `cassandra-cpp` to
  unbuffered I/O; `BufReader`/`BufWriter` fixed it.
- **Wake discipline**: `watch::send` wakes *all* watchers and `broadcast` drains the whole
  waiter list, one wakeup per receiver per send, so size fanout accordingly [source]. Scheduler
  defaults [source]: `event_interval` is 61. `global_queue_interval` is 31 on the current-thread
  scheduler; unless you set it, the multi-thread scheduler computes it with a heuristic targeting
  10 ms between global-queue checks. The LIFO slot helps message passing but can't be stolen,
  which can lower throughput when polls run long (`disable_lifo_slot`, unstable).
- **Cancellation is a correctness surface** [source: `tokio::select!` docs]. Cancel-safe: `recv`,
  `read`, `accept`, `StreamExt::next`. Not safe, data loss: `read_exact`, `read_to_end`,
  `write_all`. Not safe, queue position: `Mutex::lock`, `Semaphore::acquire`, `Notify::notified`.
  Fix patterns: `Sender::reserve` before building the message (dropping it still loses your place
  in line), and `write_all_buf` with a `Cursor` so partial writes survive. **Futurelock**
  (`select!` over `&mut future` plus an `.await` in a handler) left essentially every incoming HTTP
  request hung in an Oxide incident. RFD 609's options are spawning or `JoinSet`, and a larger
  channel with `try_send`. io_uring runtimes additionally break drop-to-cancel (dropping an
  `accept()` future leaks the kernel-completed connection), a thread-per-core caveat; epoll drivers
  don't.
- **Diagnose with tokio-console** (`RUSTFLAGS="--cfg tokio_unstable"`): five default lints,
  self-wakes (>50% of wakeups), lost-waker, never-yielded, auto-boxed-future, and large-future,
  plus per-task poll-time histograms.
- Known traps: Tokio's `test-util` feature in a release build used to put a mutex in
  `Instant::now()`. Since Tokio 1.26 ([tokio#5513](https://github.com/tokio-rs/tokio/pull/5513))
  that path is skipped unless `time::pause()` was called, but keep the feature out of release
  dependencies anyway. `tokio::fs` runs ordinary blocking file calls on the `spawn_blocking` pool
  [source], so code already on a blocking thread should call std directly.

Links: https://github.com/jimblandy/context-switch ,
https://tokio.rs/tokio/tutorial/spawning ,
https://users.rust-lang.org/t/when-join-is-slower-than-awaiting-on-multiple-tokio-tasks-how-so/106971 ,
https://ryhl.io/blog/async-what-is-blocking/ ,
https://tokio.rs/blog/2020-04-preemption ,
https://www.scylladb.com/2022/01/12/async-rust-in-practice-performance-pitfalls-profiling/ ,
https://sunshowers.io/posts/cancelling-async-rust/ ,
https://rfd.shared.oxide.computer/rfd/0609 ,
https://tonbo.io/blog/async-rust-is-not-safe-with-io-uring ,
https://tokio.rs/blog/2021-12-announcing-tokio-console

## Serialization: parse vs zero-copy

Decision rule: **zero-copy wins only when the data is much larger than the slice you consume**;
if you'd materialize everything anyway, serde + a parse-based format is fine (and smaller on the
wire).

Numbers below are from [rust_serialization_benchmark](https://github.com/djkoloski/rust_serialization_benchmark)
as of its 2026-10-05 run (x86-64 Linux, rkyv 0.8.18, capnp 0.27.2, flatbuffers 25.12.19, postcard
1.1.3, bitcode 0.6.9). rkyv's author is one of its maintainers, so treat them as author-affiliated.

- **rkyv**: total zero-copy for Rust types. The buffer *is* the struct (relative pointers,
  mmap-friendly, with limited in-place updates through `Seal`). On the `log` dataset, access takes
  about 1.25 ns against about 1.56 ms to deserialize. Costs: untrusted input needs upfront validation
  (5.3 ns on flat `mesh` data, 329–460 µs on the structure-heavy sets), the wire is about 40–44% larger
  than postcard and bitcode on `log`, and it has **no schema evolution and no cross-language support**,
  per rkyv's own feature comparison. Gotcha: buffers must be aligned, which bites with framing libraries handing you unaligned slices
  (Iggy's post quotes the rkyv book's "16-aligned memory should be sufficient"; there is also an
  `unaligned` feature).
  Iggy found rkyv "spreads through your entire application" and replaced it with its own index-vector
  format; its consumer throughput went 2.1 → 4.0 GB/s against its earlier *non-zero-copy* path, not
  against rkyv (single vendor).
- **Arrow IPC/Flight**: columnar zero-copy. An IPC file can be memory-mapped, "avoiding any
  deserialization cost and extra copies" (Arrow FAQ), and the format narrows the data model in exchange.
  Validation isn't free by default: arrow-ipc 60.1 validates on read, and skipping that is an `unsafe`
  opt-in (`FileDecoder::with_skip_validation`) [source]. arrow-select's filter kernel can copy runs of
  selected rows through `SlicesIterator` instead of per-index copies [source].
- **capnp**: for cross-language use and schema evolution, with validation on demand as you chase
  pointers. Access takes 64–94 ns. Its validated read beat rkyv's validated read on `log` (151 µs vs
  378 µs), `minecraft_savedata`, and `mk48`, and lost on `mesh` (2.26 ms vs 39 µs). flatbuffers' verifier
  took 2.07–6.25 ms on the structured sets, and the benchmark's footnote records no buffer mutation for
  `flatbuffers` or `capnp` from Rust.
- **postcard / bitcode**: smallest wire (725 and 704 KB vs rkyv's 1011 KB on `log`), and postcard is
  `#![no_std]`-first. The right default for small fully-consumed messages. Serde borrowing pitfall
  (compile-tested with serde_json on rustc 1.99.1): a bare `&'a str` field errors *at runtime* on escaped
  strings. Use `Cow<'a, str>` with `#[serde(borrow)]`, which borrows when it can and owns when it must;
  without the attribute, `Cow` always allocates ([serde#1852](https://github.com/serde-rs/serde/issues/1852)).

https://github.com/rkyv/rkyv/blob/master/book_src/zero-copy-deserialization.md ,
https://github.com/rkyv/rkyv/blob/master/book_src/feature-comparison.md ,
https://arrow.apache.org/faq/ ,
https://iggy.apache.org/blogs/2025/05/08/zero-copy-deserialization/

## Runtime specialization: when JIT beats generic code

Specialize at runtime only when **`compile_cost / expected_runs << (generic_time − specialized_time)`**
AND dispatch overhead dominates the generic path. The canonical counterexamples: BurntSushi's point that
the DFA mostly removes interpretation overhead in regex, since a transition table already removes dispatch
([regex#325](https://github.com/rust-lang/regex/issues/325)), and DuckDB's interpreted-but-vectorized engine
(2048-row vectors by default, `DEFAULT_STANDARD_VECTOR_SIZE` [source]), which removes dispatch without compiling anything.

Where compiling does pay, in HyPer's [PVLDB 2011 paper](https://www.vldb.org/pvldb/vol4/p539-neumann.pdf)
[author]: Q1 of the TPC-CH benchmark ran in 35 ms with the LLVM backend (16 ms to compile), against 72 ms on
MonetDB, 98 ms on VectorWise, 4221 ms on "DB X", and 142 ms (1556 ms to compile) when HyPer generated C++. LLVM
compile time across Q1–Q5 was 16–41 ms, so the formula above still decides for short-lived queries.

Tier menu for a Rust service:

- **Remove compile from the critical path first** (AOT + cache). This is
  [Wasmtime's own guidance](https://docs.wasmtime.dev/examples-fast-compilation.html): runtime specialization
  you can precompute is build-time specialization.
- Startup-latency tier: **copy-and-patch** (the technique behind CPython's experimental JIT, which has no
  runtime dependencies, per [PEP 744](https://peps.python.org/pep-0744/)). On TPC-H it generated code two orders
  of magnitude faster than LLVM -O0, and that code ran 14% faster than -O0 [author,
  [paper](https://fredrikbk.com/publications/copy-and-patch.pdf)]. **dynasmrt** is a Rust runtime assembler for hand-built single-pass compilers.
- Optimizing tier: **Cranelift**: ~2% slower code than V8 TurboFan, ~14% slower than LLVM (WAVM), at about 10×
  LLVM's compile speed [3p, the copy-and-patch paper's Fig 22, cited by
  [Cranelift's README](https://github.com/bytecodealliance/wasmtime/blob/main/cranelift/README.md)].
- The Rust-native third way: **regex-automata's lazy DFA** compiles at match time, bounded at one state per byte
  searched, so it amortizes without executable memory. A 2026 community Cranelift-DFA experiment in
  [regex#325](https://github.com/rust-lang/regex/issues/325) reported about 2.5× on one lexer benchmark. The regex
  maintainer objected that it needs the full DFA built ahead of time, "mostly a non-starter" for a general engine.

## Wire stack and embedded storage

Both have their own skills. `rust-service-comms` covers HTTP transport (hyper h1/h2/h3 tuning, client pools), the
tonic/gRPC stack, wire-format choice, `bytes::Bytes` discipline, and router and middleware costs.
`rust-embedded-storage` covers engine picks (fjall, redb, LMDB, SQLite), per-write durability, and LSM tuning. The
architecture choices here decide where those costs land; tune them there.

## Production case studies

Eight studies, indexed below. Full detail with all numbers, labels, and sources is in
`references/production-case-studies.md`. Numbers are the sources' own reports, not reproduced here.

1. **Cloudflare 1.1.1.1 DNS cache**: frozen-data memory layout. `Box<[T]>`/`Box<str>` over Vec/String for
   write-once values, padding-aware struct surgery (bitflags; removing small fields can shrink a struct by more
   than the fields), key-derived field elision, boxing only rare-huge enum variants, and the payoff: hot immutable
   payload as one length-prefixed blob built through a reusable scratch buffer, memcpy'd on read (−5% lookup
   latency and +13% insert throughput from the blob alone). All five changes: 953 → 420 B per entry, +43% insert
   throughput, −19% lookup latency, about 100 TB freed fleet-wide.
2. **Pingora**: work-stealing threads over worker processes, so connection pools span all threads (nginx's
   per-worker pools *degrade* reuse as you scale); flip the iteration direction for small-dynamic-vs-large-static
   comparisons (3.65 → 1.53 µs from the flip, 0.93 µs with a purpose-built trie); a lock-free count-min sketch (10 ns
   vs 51 ns per event against `Mutex<HashMap>` single-threaded, a tie with DashMap on eight threads, 26 KB vs 53 MB);
   fork+execve graceful restarts through inherited listener fds.
3. **GitHub Blackbird**: shard by content hash (dedup falls out: 115 TB → 25 TB index), delta indexing with
   approximate-MST similarity-ordered ingest, dynamic sparse ngrams.
4. **Zed project search**: latency is a scheduling property. `select_biased!` poll ordering, so rare expensive
   confirmation runs ahead of cheap filtering, cut first-match latency ~524× with total time close to unchanged
   (16.8 → 13.96 s).
5. **Component ≠ system**: ast-grep's +30% parser initially slowed the app (per-parser VM arena reservations);
   Discord's Go GC scanned the whole LRU cache every 2 min (a GC that scans long-lived structures couples cache size
   to tail latency); Figma: measure RSS, not allocated bytes.
6. **Cache tiers and the kernel boundary**: uv's global cache with hardlinks or reflinks; ketama ring sizing from the
   CV formula plus 6-byte packed points; io_uring guardrails (batch enters; a disputed test has io_uring ~3× behind
   epoll at 64-byte streaming; O_DIRECT means you own readahead); preserve sendfile/`copy_file_range` copy shapes; kTLS
   with `splice` makes L4 forwarding possible across a TLS hop, while most of the measured gain came from deleting the
   L7 hop.
7. **rustls**: win by staying out of the data path. An API-forced extra copy left receive throughput 7–17% behind OpenSSL
   in early 2024; jemalloc more than doubled send throughput against glibc malloc; a mutex→RwLock ticket-path fix removed
   common-case contention; provider-level *dynamic* dispatch measured mildly positive, which suggests dispatching
   dynamically at the provider boundary and statically inside per-byte kernels.
8. **wgpu arcanization**: `Arc`-clone out of the lock (technique 12).

## TigerBeetle in one paragraph (contrast case)

TigerBeetle is the contrasting sibling: a **single-threaded-per-replica** event
loop over a hand-written completion-style io_uring/kqueue/IOCP dispatcher;
**no dynamic allocation after startup**; fixed 128-byte, cache-line-aligned account
and transfer structs; batch size capped by message size (a 1 MiB message minus its
128-byte header gave **8191** per message in the 2022 post, while today's docs say
8,190 per query on the performance page and 8189 events per request on the requests
page, so quote the docs); at most one request in flight per client; Direct I/O with
its own page cache (one copy out of the kernel's TCP buffer, then zero-copy from
protocol to disk); and an LMAX-derived core using strict single-threading to enforce a
single writer. Throughput comes from batching, with consensus cost paid once per
batch; its docs say more nodes add reliability, not throughput, and data-parallel
thread pools inside a replica are not part of the design. Determinism is a stated
reason for the single-threaded I/O loop, alongside simplicity, enabling their
deterministic simulation testing; their 2022 post says the I/O code was adopted into
Bun. Full detail and the side-by-side with SpacetimeDB:
`references/spacetimedb-case-study.md`.

## Discipline

- Label vendor numbers as vendor numbers in anything you write; none of the
  TPS/latency figures in this skill were independently reproduced.
- Adopt techniques in the order of the contention math: shrink the critical
  section → move I/O out of it → then partition, pool, and precompute.
- Re-benchmark after each change; the c410-f3r result is the standing warning
  that runtime/architecture wins are workload-specific.
- The file:line citations in the reference file are from
  clockworklabs/SpacetimeDB commit `620838f` (2026-11-05) and will drift; re-derive
  them, or search by the symbol names given, before quoting in user-facing output.

## Reference files

- `references/spacetimedb-case-study.md`: the file:line evidence for every SpacetimeDB claim
  above, plus the TigerBeetle side-by-side.
- `references/production-case-studies.md`: Cloudflare's DNS-cache frozen-data layout; Pingora
  threading, trie-hard, the count-min sketch, and ecdysis; Blackbird sharding; Zed's
  latency-vs-throughput scheduling; component-vs-system counterexamples (ast-grep, Discord,
  Figma); uv's cache tier, ketama ring math, io_uring guardrails, zero-copy copy shapes, and
  kTLS with `splice`; rustls; wgpu arcanization. Labels and sources are inline.
