# Sources & Provenance: `rust-parallel-cache`

Extracted from `languages/rust/rust-parallel-cache/SKILL.md` and `references/*.md` during skill slimming.

## Host & Verification Provenance

- **Research host**: Apple M3 Max, macOS 27, 16 cores (12 P + 4 E), `rustc 1.98.1–1.99.1`.
- **Live re-verification date**: 2026-11-05 (earlier sessions: original, two re-runs, first audit, 2026-09-29).
- **Linux/NUMA/x86**: Documentation-sourced from man pages, kernel docs, and vendor specs; no Linux host was available in research sessions.
- **Label definitions**: `[measured]` = measured on M3 Max; `[sourced]` = man pages/kernel docs/vendor specs; `[vendor]`/`[author]` = vendor/author-reported; `[3p]` = independent third party.

### False Sharing Session Log (M3 Max, 4 threads × 20M `fetch_add`, best-of-3)

- Session 1: packed 48.8 ns/op vs padded 3.4–3.9 ns/op.
- Sessions 2–3: packed 36.7–37.1 ns/op vs padded 2.7 ns/op.
- First audit (18 runs, `crossbeam-utils 0.8.23`): packed 8.0–8.5 ns/op vs `align(64)` 0.59–0.73 vs `align(128)` / `CachePadded` 0.47–0.50 (16.6–17.5×). Unaligned straddle probe understated penalty at 2.1–3.8 ns/op.
- 2026-09-29: packed 6.21 ns/op vs `CachePadded` 0.49 ns/op (12.7×).
- 2026-11-05 (`rustc 1.99.1`): packed 7.88–8.46 ns/op vs `align(64)` 1.16–2.13 vs `align(128)` 1.06–1.57 vs `CachePadded` 1.05–1.18 (7.0–7.5×). `Relaxed` vs `SeqCst` measured 8.28 vs 8.45 and 7.9–8.5 vs 8.6–8.9 ns/op.

### Apple Silicon QoS Session Log (BACKGROUND `0x09` vs USER_INTERACTIVE `0x21`)

- Original research (calling thread): ~2.4× (72–83 ms vs ~31 ms).
- First audit: main thread 2.2× (722 vs 325 ms); spawned worker (readback `0x09`) ~1.0×; whole process (`taskpolicy -b`) ~3×.
- 2026-09-29: main thread 5.6× (285–295 vs 51–52 ms); spawned worker 3.1–3.3× (261–276 vs 82–84 ms); 8-thread pool 3.4–4.6×; 16-thread pool 6.6×.
- 2026-11-05 (`rustc 1.99.1`): main thread ~14–17× (21759 vs 1290–1534 ms); spawned worker (readback `0x09`) ~1.05× (1328 vs 1258 ms); 8 concurrent workers up to ~5× staggered (BG 1437–6941 ms vs UI 1193–1522 ms).
- `core_affinity::set_for_current` returns `false`; `thread_policy_set(THREAD_AFFINITY_POLICY)` returns `KERN_NOT_SUPPORTED (46)` (re-verified 2026-11-05).

## Crate Status Snapshot (crates.io, checked 2026-11-05)

- `crossbeam-epoch` 0.9.21 (2026-09), `crossbeam-channel` 0.5.17 (2026-09), `crossbeam-deque` 0.8.8 (2026-09), `rayon` 1.12.0 / `rayon-core` 1.13.0
- `kanal` 0.1.1 (2025-03), `flume` 0.12.0 (2025-12, casual maintenance mode)
- `dashmap` 6.2.1 (2026-05), `papaya` 0.2.5 (2026-08), `scc` 3.8.8 (2026-09, codeberg)
- `left-right` 0.11.8 (2026-07), `evmap` 11.0.0 (2025-10), `arc-swap` 1.9.3 (2026-10), `seize` 0.5.1 (2025-09)
- `hashbrown` 0.17.1 (2026-05), `foldhash` 0.2.0 (2025-08)
- `flurry` 0.5.2 (2024-11), `seqlock` 0.2.0 (2023-03), `contrie` 0.1.4 (2019-07), `haphazard` 0.1.8 (2023-12)
- `loom` 0.7.2 (2024-04), `shuttle` 0.9.9 (2026-10-29)
- `core_affinity` 0.8.3, `hwloc2` 2.2.0 (2020-05-22), `hwlocality` 1.0.0-alpha.13 (2026-09-30), `raw-cpuid` 11.6.0, `gdt-cpus` 0.2606.1, `qos-threads` 0.1.3 (2026-08), `eco-mode` 0.0.1, `darwin-kperf` 0.1.1
- `tikv-jemalloc-sys` 0.7.1 (jemalloc 5.3.1), `tikv-jemalloc-ctl` 0.7.0, `libmimalloc-sys` 0.1.49, `bumpalo` 3.20.3

## External URLs & Citations

### Scheduling, Memory Copy, Layout & PMU
- Bevy 0.14 executor scheduling (30 µs wake-up, 140→25 µs merged systems): https://github.com/bevyengine/bevy-website/blob/main/release-content/0.14/release-notes/11906_Run_the_multithreaded_executor_at_the_end_of_each_system_t.md
- ClickHouse *How to Move Bytes Around* (Alexey Milovidov, 2026-fosdem-memcpy): https://presentations.clickhouse.com/2026-fosdem-memcpy/
- SoA vs AoS set-aliasing on Intel L1d (Peter Cordes): https://stackoverflow.com/a/40169187
- Split re/im complex pairs for SIMD (chtz): https://stackoverflow.com/a/45401182
- macOS PMU `mperf` CLI: https://github.com/tmcgilchrist/mperf
- Linux kernel false-sharing docs: https://docs.kernel.org/kernel-hacking/false-sharing.html

### Eviction, Allocators & Cache Accounting
- SIEVE eviction policy: https://cachemon.github.io/SIEVE-website/blog/2023/12/17/sieve-is-simpler-than-lru/
- Caffeine / W-TinyLFU design: https://highscalability.com/design-of-a-modern-cache/
- moka admission/eviction policies & simulator runs: https://github.com/moka-rs/moka/wiki#admission-and-eviction-policies
- moka cache chooser (Quick Cache → S3-FIFO): https://github.com/moka-rs/moka#choosing-the-right-cache-for-your-use-case
- 2-random eviction (Dan Luu): https://danluu.com/2choices-eviction/
- Twitter twemcache eviction strategies: https://github.com/twitter/twemcache/wiki/Eviction-Strategies
- Cloudflare 1.1.1.1 resolver cache (LMDB → ARC): https://blog.cloudflare.com/big-pineapple-intro/
- Cloudflare DNS cache memory optimization (953→420 B/entry): https://blog.cloudflare.com/dns-cache-memory-optimization-1111/
- Cloudflare pingora-ketama v2 ring sizing (-100 TB): https://blog.cloudflare.com/saving-100-tb-of-ram-with-math/
- Discord request coalescing: https://discord.com/blog/how-discord-stores-trillions-of-messages
- Rust and memory allocators (jemalloc background_thread): https://pranitha.dev/posts/rust-and-memory-allocators/
- Svix heap fragmentation & jemalloc: https://www.svix.com/blog/heap-fragmentation-in-rust-applications/
- Meilisearch jemalloc, bumpalo & mimalloc: https://blog.kerollmops.com/the-good-the-bad-and-the-leaky-jemalloc-bumpalo-and-mimalloc-in-meilisearch
- Quickwit glibc page-fault investigation: https://quickwit.io/blog/performance-investigation
- TidesDB TPC-C allocator analysis: https://tidesdb.com/articles/tpcc-analysis-jemalloc-mimalloc-tcmalloc-tidesql-and-innodb-in-mariadb-v11-8-6/
- rustc 5% faster (THP & mimalloc): https://kobzol.github.io/rust/rustc/2023/10/21/make-rust-compiler-5percent-faster.html
- mimalloc stranded memory (pwy.io): https://pwy.io/posts/mimalloc-cigarette/
- Tweag static-link musl with mimalloc: https://www.tweag.io/blog/2023-08-10-rust-static-link-with-mimalloc/
- snmalloc message-passing deallocation: https://github.com/microsoft/snmalloc
- curl memory use (OpenSSL vs rustls allocations): https://daniel.haxx.se/blog/2025/07/08/keeping-tabs-on-curls-memory-use/
- rustc perf-book heap allocations: https://nnethercote.github.io/perf-book/heap-allocations.html
- Firefox MemShrink size-class rounding: https://aosabook.org/en/posa/memshrink.html
- THP `always` vs `madvise` phantom RSS (358 MB→87 MB): https://dev.to/reloading/358-mb-rss-52-mb-live-heap-where-the-rest-went-mn6
- toktrack cold/warm mtime cache split: https://github.com/mag123c/toktrack

### Concurrent Maps, Hashers, Reclamation, Rings & Validation
- conc-map-bench: https://github.com/xacrimon/conc-map-bench
- Designing papaya: https://ibraheem.ca/posts/designing-papaya/
- flurry deprecation note: https://github.com/jonhoo/flurry
- Rust internals new default hasher thread: https://internals.rust-lang.org/t/a-new-default-hasher-for-hashmap/9747
- rustc perf-book hashing: https://nnethercote.github.io/perf-book/hashing.html
- foldhash: https://github.com/orlp/foldhash
- Go 1.24 SwissTable blog: https://go.dev/blog/swisstable
- crossbeam#221 "Mustardwatching": https://github.com/crossbeam-rs/crossbeam/issues/221
- crossbeam-rs/rfcs#25: https://github.com/crossbeam-rs/rfcs/issues/25
- haphazard: https://github.com/jonhoo/haphazard
- seize (hyaline reclamation): https://github.com/ibraheemdev/seize
- seqlock: https://github.com/Amanieu/seqlock
- arc-swap: https://github.com/vorner/arc-swap
- left-right: https://docs.rs/left-right/latest/left_right/
- Optimizing a lock-free SPSC ring buffer (David Alvarez Rosa): https://david.alvarezrosa.com/posts/optimizing-a-lock-free-ring-buffer/
- C MPMC ring (h4x0r.org): https://h4x0r.org/ring/
- Zig per-producer MPSC ring (ringmpsc): https://github.com/boonzy00/ringmpsc
- loom: https://github.com/tokio-rs/loom
- shuttle: https://github.com/awslabs/shuttle

### Channels, Actors, Zero-Copy & Runtimes
- Forum channel bench (`black_box` fix): https://users.rust-lang.org/t/simple-and-fast-channel-too-good-to-be-true/104036
- flume PR #130 (`spin` feature / RTOS): https://github.com/zesterer/flume/pull/130
- flume issue #162 (std crossbeam): https://github.com/zesterer/flume/issues/162
- flume issue #105 (high contention): https://github.com/zesterer/flume/issues/105
- rust-channel-benchmarks: https://github.com/fereidani/rust-channel-benchmarks
- kanal issue #12 (async spin-wait collapse): https://github.com/fereidani/kanal/issues/12
- rust-actors-benches: https://github.com/xuchaoqian/rust-actors-benches
- Actors with Tokio (Alice Ryhl): https://ryhl.io/blog/actors-with-tokio/
- tokio-uring: https://github.com/tokio-rs/tokio-uring
- rust_serialization_benchmark: https://github.com/djkoloski/rust_serialization_benchmark
- memmap2-rs: https://github.com/RazrFalcon/memmap2-rs
- monoio benchmark docs: https://github.com/monoio-rs/monoio/blob/master/docs/en/benchmark.md
