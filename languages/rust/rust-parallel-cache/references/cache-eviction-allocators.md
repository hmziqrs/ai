# Cache eviction policies, allocators, and cache-memory accounting

Three decisions covered here: which eviction/admission policy, which allocator,
and how to measure per-entry cache memory. Every number is **author-, vendor- or
engineer-reported** unless marked otherwise, with sources inline. Nothing was
reproduced on this host except the API and option checks marked **[local]**
(rustc 1.99.1, Apple M3 Max, 2026-11-05). Companion: the frozen-data *layout*
techniques (Box vs Vec, bitflags packing, blob storage) live in
`rust-fast-architecture/references/production-case-studies.md`. This file
covers the policies and the allocator beneath them.

## 1. Eviction / admission policy chooser

Default in most Rust caches is LRU or TinyLFU. Pick deliberately:

| Policy | Mechanics | Evidence (author-run unless noted) | Use when |
|---|---|---|---|
| **LRU** (baseline) | exact recency order | the comparison point for everything below | small caches and stable workloads; rarely the end state for a hot cache |
| **2-random** | evict the LRU of 2 random candidates | *third-party* (Dan Luu, simulated CPU caches on SPEC CPU): LRU edges it on small caches and it edges LRU on the largest; it still needs recency data per entry | you want near-LRU quality without maintaining a recency list on hits. The evidence is CPU caches, so test on your own traces |
| **SIEVE** | one FIFO queue + visited bit + moving hand; **no promotion on hit** (retained objects stay in place, so no lock or pointer churn on the read path) | academic eval, 1,559 traces / 247B requests: beats all state-of-the-art policies on >45% of traces; mean 21% FIFO miss-ratio reduction on a large CDN dataset; ≤21 lines to swap for LRU (lru-rs: 16); 16% faster than optimized LRU single-threaded, >2× at 16 threads (Cachelib). Scan-resistant for larger-than-cache scans, but it has **no ghost cache**, and at small cache sizes the authors call a ghost "critical to be scan-resistant" | the default recommendation for a lazy/low-contention eviction upgrade |
| **TinyLFU** (moka's current) | frequency-sketch admission + LRU eviction | moka's wiki, Caffeine's simulator with a moka v0.7.0 driver: on the ARC-DS1 database trace its hit ratio **dropped at max size 6M entries where W-TinyLFU stayed near-optimal**. The wiki reports the drop, not its cause | small-to-medium caches; revisit before huge sizes |
| **W-TinyLFU** (Caffeine) | CountMin sketch with periodic aging + admission **window** (small LRU absorbing bursts) + segmented LRU with the protected segment capped at 80% | reads scale linearly with CPUs at ~33% of raw hash-table throughput; ~10% write penalty | skewed (Zipf-ish) traffic where you can pay the machinery |
| **S3-FIFO family** | FIFO-based, scan-resistant | quick_cache: its docs describe a modified Clock-PRO "very similar" to S3-FIFO; moka's README table lists it as S3-FIFO | scan-heavy workloads where SIEVE suffers |
| **ARC** | adaptive replacement: balances recency and frequency lists, with ghost lists | Cloudflare's 1.1.1.1 resolver cache replaced LMDB with ARC, noting "the data structure is resistant to scans"; zone-enumeration scans had been filling the cache (2023 post) | mixed recency/frequency with scan resistance |

**The pattern, and its limits:** 2-random and SIEVE both give up exact recency
and lose little or gain. That is two sources, not a law. Twitter's twemcache
random slab eviction is a different argument: its wiki favours it for adapting
to shifting item sizes (slab calcification) and says LRU should work well when
sizes are stable and temporal locality holds.

### Concurrency recipe (Caffeine/moka line)

- Record reads into a **striped ring buffer** (stripe chosen by a thread-specific
  hash, stripes grow on contention, *recordings are dropped when full*; Caffeine
  reports no meaningful impact because W-TinyLFU still identifies hot entries).
  Writes go to a concurrent queue with an immediate drain. An entry lifecycle
  state machine prevents out-of-order replay from retaining dangling references.
- Expiration as data structure: fixed TTL/TTI durations allow O(1) time-ordered
  queues *reusing the eviction queues*, instead of an O(lg n) priority queue or
  scavenger sweeps.
- **Request coalescing for the backing store** (Discord's data services): the
  first requester spins up a worker task and followers subscribe to it, which
  shields the database from stampedes on the same row.
  Source: https://discord.com/blog/how-discord-stores-trillions-of-messages

Sources: https://cachemon.github.io/SIEVE-website/blog/2023/12/17/sieve-is-simpler-than-lru/ ;
https://highscalability.com/design-of-a-modern-cache/ ;
https://github.com/moka-rs/moka/wiki#admission-and-eviction-policies (TinyLFU/W-TinyLFU simulator runs) ;
https://github.com/moka-rs/moka#choosing-the-right-cache-for-your-use-case (README table: Quick Cache → S3-FIFO) ;
https://danluu.com/2choices-eviction/ ;
https://github.com/twitter/twemcache/wiki/Eviction-Strategies ;
https://blog.cloudflare.com/big-pineapple-intro/ (1.1.1.1 resolver cache: LMDB → ARC, scan-resistance rationale)

## 2. Allocator decision rules for Rust services

The allocator is a speed-vs-RSS dial, and a churn-dependent one:

| Allocator | Wins when | Loses when / costs | Production evidence |
|---|---|---|---|
| **glibc (default)** | low allocation churn; single-threaded | bursty async loads: freed-under-live chunks are trapped, RSS pins at prior peaks; the dynamic mmap threshold causes page-fault hotspots after frees | quickwit: 700 vs 350 MB/s swing from one dead ~4 MB allocation (a 1M-element `Vec<u32>`, mmap'd at 4,001,792 B; see below); pranitha.dev: RSS pinned at burst peaks |
| **jemalloc** (`tikv-jemallocator`) | RSS control + fragmentation + tooling; high-churn engines | config surface; binary size | background purging on decay timers returned unused pages between bursts (pranitha.dev); replaced Svix's stair-step RSS with a rise-and-fall profile (https://www.svix.com/blog/heap-fragmentation-in-rust-applications/); *engine-vendor TPC-C* (TidesDB-run, non-Rust): ~75.1k NOPM vs mimalloc ~42.7k on the TidesDB LSM engine, while InnoDB stayed within 2.1%, so allocator impact depends on the engine |
| **mimalloc** | raw multithreaded speed; musl static builds | memory stranded on threads that stop allocating (cross-thread frees are reconciled only when the owning page is next revisited); rejected by rustc for up to +35% memory (it did give a ~5% compile-time reduction) | static-musl wasmtime on 48 logical cores: 92 s → 3.83 s, vs glibc's 4.45 s (Tweag: https://www.tweag.io/blog/2023-08-10-rust-static-link-with-mimalloc/); pwy.io: 4 GB extra from spawned-then-sleeping workers, fixed by a dedicated long-lived refresh thread, keeping the ~10% speed. Meilisearch's memory growth stayed on mimalloc v2 and closed up on v3. The `mimalloc` crate builds v3 by default, with v2 behind a `v2` feature **[source: libmimalloc-sys 0.1.49]**; pranitha.dev, describing v3's cross-thread free list, still saw flat RSS under Tokio |
| **snmalloc** | cross-thread free + batch deallocation ("a novel message passing scheme" that "enables 1000s of remote deallocations to be performed with only a single atomic operation") | no third-party production Rust numbers found | design-level evidence only (README; https://github.com/microsoft/snmalloc) |
| **Arena/bump** | scoped phases (request handling, indexing batches) | destructors don't run: `bumpalo`'s `into_bump_slice` skips drop glue **[local: 0 drops, bumpalo 3.20.3]**; a std Vec inside the arena leaked for ~1.5 years in Meilisearch | Meilisearch PR #6212 |

Rules worth teaching verbatim:

1. **One allocator per process.** When a C library (LMDB, a TLS stack) allocates
   under its own allocator, freed pages can't be reused by the Rust side.
   Meilisearch's "leak" disappeared when the whole process shared jemalloc via
   `LD_PRELOAD`, and came back when it shared mimalloc v2, so unifying is
   necessary but the allocator still matters. Verify with `nm` that malloc
   resolves to the intended symbol. curl's numbers make the same point from the
   other side: one fetch of curl.se is about 134 allocations by curl+libcurl,
   against >54,000 (OpenSSL 3.5) or 2,176 (rustls) including the TLS stack
   (https://daniel.haxx.se/blog/2025/07/08/keeping-tabs-on-curls-memory-use/).
2. **Allocator-swap as differential diagnostic.** A suspected leak that changes
   behavior when you swap `#[global_allocator]` is allocator behavior, not a
   leak. Prove not-a-leak with DHAT first (peak heap vs alive-at-end), then pick
   the allocator for the RSS/latency shape you want. rustc rule of thumb
   (perf-book): reducing allocation rates by 10 per million instructions can give
   about 1%.
3. **jemalloc RSS-return recipe (bursty async loads)**: turn on
   `background_thread:true` (or the crate's `background_threads` feature). That is
   the setting that changes behaviour:
   pranitha.dev's environment also lists `dirty_decay_ms:10000, muzzy_decay_ms:0`,
   which are already the defaults **[local: tikv-jemalloc-sys 0.7.1, jemalloc
   5.3.1]**. The same list's `thp: madvise` is the system THP mode, not something
   to put in the config: `opt.thp` accepts only `default`, `always` and `never`,
   and `thp:madvise` prints `Invalid conf value` at startup **[local + source:
   `thp_mode_names` in `pages.c`]**. Background threads exist only on selected
   pthread-based platforms; on macOS jemalloc warned at startup that the option
   "currently supports pthread only" **[local]**.

   Profiling: enable `tikv-jemallocator`'s `profiling` feature, start with
   `prof:true,prof_active:false`, and toggle at runtime through the `prof.active`
   mallctl. Set options through `_RJEM_MALLOC_CONF` while symbols are prefixed
   (the default, and always on Apple targets); plain `MALLOC_CONF` was ignored
   there **[local]**.

   ```rust
   // tikv-jemalloc-ctl 0.7.0. Run with _RJEM_MALLOC_CONF=prof:true,prof_active:false
   // Ok(()) on that config. `prof_active` is an unknown mallctl name and
   // `opt.prof_active` is read-only [local].
   let on: Result<(), _> = unsafe { tikv_jemalloc_ctl::raw::write(b"prof.active\0", true) };
   ```
4. **THP is a separate lever**: rustc with `thp:always,metadata_thp:always` →
   ~5% less wall time, ~60% fewer page faults, **~15% more memory on average, up
   to ~35%** (author-run on perf.rust-lang.org). Memory regressions like this also
   blocked mimalloc for rustc. Speed vs RSS, decided by which one you're paid for.
   **Check the system-wide setting before profiling "phantom" RSS**: a Rust service
   with 52 MB of live heap at 358 MB RSS (jemalloc + THP `always`) dropped to
   **87 MB** by switching the system to `madvise` with zero application changes;
   the author attributes it to THP interacting with jemalloc and the workload's
   allocation pattern. Diagnose with `smaps_rollup` (Rss vs AnonHugePages) and
   allocator stats before touching code.
   https://dev.to/reloading/358-mb-rss-52-mb-live-heap-where-the-rest-went-mn6
   (the longer write-up it links, on certstream.dev, returned 404 on 2026-11-05.)
   THP's *latency* side (compaction stalls, the Redis fork/COW case) is in
   `references/numa-pinning.md`.
5. **glibc page-fault diagnosis** (quickwit): a hot loop slowing down after frees
   → check `perf` for page faults inside `resize_inner`/`copy_nonoverlapping`, and
   `strace -e trace=mmap,munmap,mremap,brk`.
   `MALLOC_MMAP_THRESHOLD_=<bytes> MALLOC_TRIM_THRESHOLD_=-1` stops the heap being
   trimmed back every iteration. Corollary from the same post: **`HashMap::
   with_capacity` matters far more than `Vec::with_capacity`**, because Vec growth
   gets `mremap` remapping while a hashmap resize *copies into freshly allocated
   (unbacked) pages*.
6. **Size-class awareness**: allocator rounding wastes up to ~50% just past powers
   of two (Firefox MemShrink: a request for slightly over 4 KB rounded to 8 KB cost
   over 700 MB on a layout-heavy test case). Request exact size-class sizes when
   you can, and remember boxing large enum variants pays rounding on every boxed
   object (Cloudflare's reason the blob layout beat boxing).

Sources: https://pranitha.dev/posts/rust-and-memory-allocators/ ;
https://www.svix.com/blog/heap-fragmentation-in-rust-applications/ ;
https://blog.kerollmops.com/the-good-the-bad-and-the-leaky-jemalloc-bumpalo-and-mimalloc-in-meilisearch ;
https://quickwit.io/blog/performance-investigation ;
https://tidesdb.com/articles/tpcc-analysis-jemalloc-mimalloc-tcmalloc-tidesql-and-innodb-in-mariadb-v11-8-6/ ;
https://kobzol.github.io/rust/rustc/2023/10/21/make-rust-compiler-5percent-faster.html ;
https://pwy.io/posts/mimalloc-cigarette/ ; https://nnethercote.github.io/perf-book/heap-allocations.html ;
https://aosabook.org/en/posa/memshrink.html ;
https://github.com/microsoft/snmalloc (README: message-passing design, 1000s of remote deallocs per atomic)

## 3. Per-entry allocation accounting (the Cloudflare harness)

The measurement rig behind the 953 → 420 B/entry DNS-cache optimization, reusable
for any cache where memory matters:

1. **Wrap `System` in a counting `GlobalAlloc`** that records number and size of
   allocations attributable to one cache entry (build the entry inside a scoped
   counter region).
2. **Pair it with speed metrics**: insert throughput and lookup latency in the same
   run, so a space win that costs speed cannot hide.
3. **Calibrate a synthetic to the production distribution** (their mix: 56% A / 25%
   AAAA / 19% TXT records, 1–4 records/entry, variable-length types randomized over
   a bounded production-approximating range: TXT sizes 64–224 bytes, "close to the
   average response size we see for variable-length record types", not the full
   real range).
4. **Validate in production with staged rollout**: track p90/p98/p99 resident memory
   per instance, and read **steady-state plateaus, not post-restart dips** (restarted
   instances refill empty caches; "instances with fuller caches saw the largest
   absolute savings").
5. State the caveats: the synthetic approximates, not reproduces, production;
   resident memory also depends on traffic mix, occupancy, and allocator state.

Source: https://blog.cloudflare.com/dns-cache-memory-optimization-1111/

## 4. Consistent-hash ring sizing (distributed caches)

From Cloudflare's pingora-ketama v2 ring (the crate's `v2` feature; −100 TB
vendor-reported): the default 160 hashes/server (nginx's hardcoded number) is usually
wrong. The coefficient of variation of per-server load is CV = √((N−1)/(Nk+1)) for N
servers × k hashes, so derive k from the error you actually need instead of maxing
it: with weighted servers at k = 100,000, the last 90,000 hashes bought ~0.7% error,
and 32-bit birthday collisions *add* error at 10k–100k hashes/server for 2,048-server
data centers. Cloudflare cut hashes per server by 90%. Pack ring points as **6 raw
bytes each** (4-byte hash + 2-byte server index) to defeat Rust's alignment padding;
the same fields as a `u32` + `u16` struct stay 8 B **[local: 6 vs 8 B]**. The post
reports that the byte-array form compiles to the same thing as `#[repr(packed)]`
without its pitfalls, and it cut consistent-hashing memory 25%:

```rust
struct Point([u8; 6]);
impl Point {
    fn hash(&self) -> u32 { u32::from_ne_bytes(self.0[0..4].try_into().unwrap()) }
    fn index(&self) -> u16 { u16::from_ne_bytes(self.0[4..6].try_into().unwrap()) }
}
```

Migrate with both rings resident and a rollout decision that is stable per request
hash, which also gives a clean rollback path.
Source: https://blog.cloudflare.com/saving-100-tb-of-ram-with-math/

## 5. Cold/warm path split for scan-built caches

toktrack (Node→Rust CLI rewrite, author-reported: about 43 s → ~1.0 s cold / ~0.04 s
warm on 3.4 GB of JSONL): cold path = full scan + build a daily summary cache; warm
path = load the cache and re-process only files with `mtime` ≥ the last checkpoint
(yesterday-midnight), with simd-json + rayon for the reparse. Generalizes to any
append-only-file workload: mtime (or size) filtering turns O(total) warm runs into
O(delta).
Source: https://github.com/mag123c/toktrack
