---
name: rust-parallel-cache
description: "Thread- and memory-level parallelism for Rust: rayon pools, core pinning, NUMA, Apple Silicon QoS, false sharing, cache tiling, allocators/eviction, concurrent maps, and channels. Not for service architecture, SIMD, or profiling."
---

# Parallel & Cache-Friendly Rust

Make threading scale: pick the right parallel shape, keep hot data on the right cores and private cache lines, and respect OS scheduling limits.

## Routing

| If the ask is… | Route to |
|---|---|
| Unclear lever, profiling, PGO/BOLT, release hygiene | `rust-superopt` |
| Swap in a SIMD crate / hand-write vector kernels | `rust-simd-crates` / `rust-simd-kernels` |
| Frozen key set / MPHF / roaring / Elias-Fano | `rust-succinct-structures` |
| Thread-per-core service design, single-writer, runtime choice | `rust-fast-architecture` |

## Step 0 — "Why doesn't adding threads help?"

1. **Serial fraction (Amdahl)**: 30% serial caps 100 cores at ~3.3×. Profile first (`rust-superopt`).
2. **False sharing / contended atomics**: packed counters cost **~7–18×** vs one per cache line.
3. **Oversubscription**: more threads than cores causes migration; nested pools fight (`RAYON_NUM_THREADS`).
4. **Memory bandwidth saturation**: check `perf stat -e cache-references,cache-misses` (Linux) or Instruments CPU Counters (macOS).
5. **Migration / locality**: unpinned threads lose L1/L2 state on migration.
6. **E-core placement (Apple Silicon)**: BACKGROUND QoS can demote CPU-bound threads (~1–17×), though not guaranteed per-thread; verify with timing.
7. **Per-item work too small**: cold OS thread wake-ups can cost up to ~30 µs, whereas warm Rayon work-stealing scheduling is much cheaper (sub-µs to a few µs) but still drowns tiny items; batch items per task.

## Parallel shape: work-stealing vs pinned shards vs hybrid

| Shape | Use when | Cautions |
|---|---|---|
| **Work-stealing** (`rayon`) | Irregular task sizes, data-parallel maps | Task migration cools per-worker caches |
| **Pinned shards** | Steady per-item load, hot per-shard state, tail SLOs | Skewed loads underutilize cores |
| **Hybrid** (`crossbeam-deque` + `Injector`) | Shards with occasional skew | Steal overhead only on spillover |

## `rayon` & warm-thread scheduling

```rust
let cores = core_affinity::get_core_ids().unwrap();
let pool = rayon::ThreadPoolBuilder::new()
    .num_threads(cores.len())
    .start_handler(move |idx| {
        core_affinity::set_for_current(cores[idx]); // pins on Linux/Win; returns false on Apple Silicon
        // Initialize per-worker / NUMA first-touch state here
    })
    .build().unwrap();
```

- `spawn_handler(|thread| ...)` is safe (`rayon-core` 1.13+) when you need custom thread names or stack sizes.
- **Cold OS wakeup vs warm Rayon steal**: a cold OS thread wake-up costs up to ~30 µs, whereas warm Rayon work-stealing dispatch overhead is orders of magnitude smaller (yet still nonzero for tiny items). Prefer sequential continuation on the already-awake thread, batch micro-tasks, and never `.await` inside rayon callbacks.
- **Aggregation under load**: combine records locally in batches and size partial maps by an explicit memory budget. Flush at the watermark to a bounded downstream queue or merge through the worker pool. If consumers drain a queue, give them independent execution capacity so blocked sends cannot occupy every worker needed to drain it. Compare throughput and peak memory under both high cardinality and skewed keys.
- **Merge proof**: use a merge operation that preserves the data contract, e.g. add partial counts per key with the same overflow policy as the serial path. Drain the final partials and join the consumer before asserting results. Compare the complete output map against a serial reference; totals and checksums alone can hide swapped or missing keys. Include disjoint keys, a shared hot key, tiny queue capacity and a deliberately slow consumer.
- **Memory and waiting**: count all maps that can coexist. With one partial per producer, a queue of capacity `Q`, and one consumer holding a map, reserve for up to `workers + Q + 1` partial maps plus the destination. Estimate allocated capacity, not just entries. A high-cardinality destination still needs a bound, partition, or spill if the workload permits one. Record both queue occupancy and time blocked in send alongside peak RSS, throughput, and latency. Compare the same skew and cardinality cases with each placement.
- Before hand-rolling `memcpy`, check if you are memory-bandwidth bound; when copying, align *stores* in the main loop after an unaligned head.

## False sharing & cache-friendly layout

```rust
use crossbeam_utils::CachePadded;
use std::sync::atomic::AtomicU64;

pub struct Counters {
    pub hits: CachePadded<AtomicU64>,   // 128 B on x86_64/aarch64/ppc64, 256 B on s390x
    pub misses: CachePadded<AtomicU64>, // or #[repr(align(128))]
}
```

- **128 B / `CachePadded`** is the portable default (covers Apple Silicon 128 B lines and Intel's line-pair spatial prefetcher).
- **Ordering is not a lever** for contended `fetch_add` (`Relaxed` vs `SeqCst` emits identical `lock xadd` on x86_64 and differs 2–10% on ARM64 LSE). Fix layout, not ordering.
- **Tiling**: use `rayon::join` at the top with a serial tiled base case sized to the **shared** cache domain (e.g., 16 MiB per 6-core cluster on M3 Max, 32 MiB per 8-core CCX on AMD Zen 4):

```rust
fn matmul_tiled(a: &[f32], b: &[f32], c: &mut [f32], n: usize) {
    const ROW_BLOCK: usize = 128;
    const T: usize = 64; // tile edge sized for shared L2/CCX
    if c.len() <= ROW_BLOCK * n {
        let m = c.len() / n;
        for i in 0..m {
            for k0 in (0..n).step_by(T) {
                for j0 in (0..n).step_by(T) {
                    for k in k0..(k0 + T).min(n) {
                        let aik = a[i * n + k];
                        for j in j0..(j0 + T).min(n) { c[i * n + j] += aik * b[k * n + j]; }
                    }
                }
            }
        }
    } else {
        let half = (c.len() / n / 2) * n;
        let (a_top, a_bot) = a.split_at(half);
        let (c_top, c_bot) = c.split_at_mut(half);
        rayon::join(|| matmul_tiled(a_top, b, c_top, n), || matmul_tiled(a_bot, b, c_bot, n));
    }
}
```
- **Set-aliasing & AoSoA**: on 32 KiB 8-way L1d, 9+ arrays spaced by 4 KiB pages conflict-miss; offset bases or use SIMD-width AoSoA (`[[f32x8; ...]]`). Split interleaved complex re/im pairs for SIMD.

## Affinity, NUMA & QoS

- **Linux**: `core_affinity::set_for_current` calls `sched_setaffinity(2)`. NUMA defaults to **first-touch**: allocate and first-write per-worker data inside the owning worker. Use `hwlocality` (not stale `hwloc2`) or raw `SYS_mbind` for explicit binding; `--interleave=all` only for >1 MB streaming.
- **Apple Silicon**: **no user-space core pinning** (`set_for_current` returns `false`, `THREAD_AFFINITY_POLICY` returns `KERN_NOT_SUPPORTED`). Use `libc::pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0)` (or `qos-threads`), read back with `pthread_get_qos_class_np`, and verify placement via timing:

```rust
let rc = unsafe { libc::pthread_set_qos_class_self_np(libc::qos_class_t::QOS_CLASS_USER_INTERACTIVE, 0) };
// QoS constants (<sys/qos.h>): USER_INTERACTIVE=0x21, USER_INITIATED=0x19, DEFAULT=0x15, UTILITY=0x11, BACKGROUND=0x09
```

Size shards per 6-core P-cluster (`hw.perflevelN.*`, not legacy `hw.l2cachesize` which mirrors E-cores).
- **Prefetch**: `_mm_prefetch` requires `unsafe` or `#[target_feature(enable = "sse")]`; stable aarch64 requires `asm!("prfm pldl1keep, [{}]", in(reg) ptr)`.

## Eviction, allocators, maps, channels & validation

- **Eviction (workload-dependent reference points)**: **SIEVE** (FIFO + visited bit, no hit promotion) is a strong low-contention default (e.g., >2× vs LRU at 16 threads in contended benches); **W-TinyLFU** for Zipf traffic; **S3-FIFO** / **ARC** for scan resistance—benchmark on your access pattern.
- **Allocators**: **jemalloc** (`tikv-jemallocator` + `background_thread:true`) returns RSS between bursts; check system THP (`madvise` vs `always` via `smaps_rollup`) before chasing phantom RSS. **mimalloc** wins raw MT speed on musl/alloc-heavy paths but can strand memory on quiet threads. One allocator per process (`LD_PRELOAD` for C libs). Arena `into_bump_slice` skips drop glue.
- **Concurrent maps & hashers (workload-specific starting points)**: write-heavy/mixed → **scc** or **dashmap**; read-heavy/tail-sensitive → **papaya**; avoid flurry under load and contrie. Rankings shift with read/write ratio, key size, and contention—benchmark on your workload. Swap hasher with map: `SipHash-1-3` (untrusted keys), `rustc-hash` (`FxHash`, trusted ints), `ahash`/`foldhash` (general), `rapidhash` (portable speed), `nohash-hasher` (random ints). Always `with_capacity` before bulk insert.
- **Reclamation & read-mostly**: `crossbeam-epoch` (traverse-heavy), `seize` (hyaline, predictable latency), `haphazard` (HP, dormant); safe read-mostly: `arc-swap` (`load` borrows), `seqlock` (`Copy`), `left-right`/`evmap` (single-writer, ~2× RAM).
- **Channels (workload-specific reference points—SPSC vs MPMC, bounded vs unbounded, and contention shift rankings)**: bounded tight-loop → **crossbeam-channel** or `std::sync_channel` (avoid `kanal` here); unbounded SPSC → **kanal**; sync/async interop → **flume** (`spin` halves contended MPMC). `black_box` received values in benches.
- **Lock-free validation**: **loom** for small exhaustive proofs (not sound for load-buffering; models `SeqCst` as `AcqRel`), **shuttle** for randomized PCT at scale, plus **miri** / **TSan** in CI.

## Reference files

| File | Read when |
|---|---|
| `references/topology.md` | Querying cache/cluster/CCX/SNC hierarchy and picking topology crates |
| `references/numa-pinning.md` | Linux pinning, NUMA first-touch/`mbind`/`hwlocality`, THP latency |
| `references/false-sharing.md` | Measurement pitfalls (straddle hazard), `perf c2c` events, padding rationale |
| `references/cache-eviction-allocators.md` | Eviction chooser, allocator tunables, counting `GlobalAlloc`, ketama sizing |
| `references/concurrent-maps-lockfree.md` | Map/hasher shootouts, reclamation, read-mostly types, SPSC ring ladder, loom/shuttle |
| `references/channels.md` | Channel chooser, `Arc` refcount tax, actor costs, `crossbeam-deque`, zero-copy `Bytes` |
