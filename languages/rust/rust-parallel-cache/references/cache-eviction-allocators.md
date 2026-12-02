# Cache eviction policies, allocators, and memory accounting

## 1. Eviction / admission policy chooser

| Policy | Mechanics | Strengths / Caveats | Use when |
|---|---|---|---|
| **LRU** | Exact recency list | High lock/pointer churn on hits | Small caches, stable workloads |
| **2-random** | Evict LRU of 2 random keys | Near-LRU without hit-list churn | Low-overhead approximation; test on traces |
| **SIEVE** | FIFO + visited bit + moving hand; **no hit promotion** | >2× vs optimized LRU @16t; ≤21 lines to swap; **no ghost cache** (weak on small block-cache scans) | Default low-contention upgrade |
| **TinyLFU** (`moka`) | Frequency sketch + LRU | Hit ratio dropped at 6M entries on ARC-DS1 where W-TinyLFU held | Small-to-medium caches |
| **W-TinyLFU** | CountMin sketch + admission window + 80% SLRU | Linear read scaling (~33% raw table throughput), ~10% write penalty | Zipf-ish skewed traffic |
| **S3-FIFO / ARC** | FIFO-based / adaptive recency+frequency with ghosts | Scan-resistant (ARC replaced LMDB in Cloudflare 1.1.1.1) | Scan-heavy or mixed workloads |

### Concurrency recipe (Caffeine / `moka` pattern)
- Record reads into a **striped ring buffer** (drop recordings when full); drain writes via a concurrent queue with an entry lifecycle state machine.
- Use O(1) time-ordered queues reusing eviction queues for fixed TTL/TTI instead of O(lg n) heaps.
- **Request coalescing**: first requester spawns the backend task; followers subscribe to shield the DB from stampedes.

## 2. Allocator decision rules

| Allocator | Wins when | Loses when / Pitfalls |
|---|---|---|
| **glibc (default)** | Low churn, single-threaded | Bursty async loads pin RSS; dynamic `mmap` threshold causes page-fault hotspots (`HashMap::with_capacity` matters more than `Vec::with_capacity` since Vec uses `mremap`) |
| **jemalloc** (`tikv-jemallocator`) | RSS control + fragmentation + high-churn engines | Config surface, binary size; `background_thread:true` unsupported on macOS |
| **mimalloc** | Raw MT speed, static musl builds | Strands memory on threads that stop allocating (v3 improves cross-thread frees; v2 behind `v2` feature) |
| **snmalloc** | Cross-thread free batching via message passing | Fewer third-party Rust production benchmarks |
| **Arena / bump** (`bumpalo`) | Scoped phases (request, batch indexing) | **`into_bump_slice` skips drop glue** — leaks `Vec`/`String` inside arena |

### Operational rules
1. **One allocator per process**: if C libs (LMDB, OpenSSL) use system `malloc`, Rust can't reuse freed pages; unify via `LD_PRELOAD` and verify with `nm`.
2. **Differential diagnostic**: if swapping `#[global_allocator]` changes RSS behavior, it's allocator retention, not a leak. Confirm with DHAT (peak vs alive-at-end).
3. **jemalloc RSS-return**: enable `background_thread:true` (`background_threads` feature). Defaults already set `dirty_decay_ms:10000, muzzy_decay_ms:0`.
   - Note: `thp:madvise` is **invalid** in `MALLOC_CONF` (`opt.thp` accepts `default`, `always`, `never` only).
   - Profiling: enable `profiling` feature, start with `_RJEM_MALLOC_CONF=prof:true,prof_active:false` (plain `MALLOC_CONF` is ignored when prefixed), toggle via `tikv-jemalloc-ctl`:
```rust
// `prof_active` is unknown and `opt.prof_active` is read-only; write `prof.active`
let on: Result<(), _> = unsafe { tikv_jemalloc_ctl::raw::write(b"prof.active\0", true) };
```
4. **THP vs phantom RSS**: check `/sys/kernel/mm/transparent_hugepage/enabled` and `smaps_rollup` (`Rss` vs `AnonHugePages`). Switching system THP `always` → `madvise` cut a jemalloc service from 358 MB RSS (52 MB live) to 87 MB.
5. **glibc tuning**: `MALLOC_MMAP_THRESHOLD_=<bytes> MALLOC_TRIM_THRESHOLD_=-1` stops repeated page-faulting after frees; diagnose with `strace -e trace=mmap,munmap,mremap,brk`.
6. **Size classes**: allocator rounding wastes up to ~50% just past powers of two; avoid boxing small/medium variants unnecessarily.

## 3. Per-entry accounting, ketama rings & cold/warm caches

- **Accounting harness** (Cloudflare 953 → 420 B/entry method):
  1. Wrap `System` in a counting `GlobalAlloc` over a scoped entry build to record allocation count + bytes.
  2. Pair with insert-throughput and lookup-latency benches so space wins cannot hide speed regressions.
  3. Calibrate a synthetic mix to production distributions and validate in prod at **steady-state RSS plateaus**, not post-restart dips.
- **Consistent-hash ring sizing**: `CV = sqrt((N - 1) / (N*k + 1))` for `N` servers × `k` hashes (don't cargo-cult 160 hashes/server; 32-bit collisions add error at high `k`). Pack ring points to 6 bytes to avoid 8-byte struct padding:
```rust
struct Point([u8; 6]);
impl Point {
    fn hash(&self) -> u32 { u32::from_ne_bytes(self.0[0..4].try_into().unwrap()) }
    fn index(&self) -> u16 { u16::from_ne_bytes(self.0[4..6].try_into().unwrap()) }
}
```
- **Cold/warm scan split**: persist a daily summary cache on cold scan; on warm runs, re-parse only append-only files with `mtime >= checkpoint` using `simd-json` + `rayon`.
