# Sources & Case Studies: `rust-fast-architecture`

Extracted and merged from `languages/rust/rust-fast-architecture/SKILL.md`, `references/production-case-studies.md`, and `references/spacetimedb-case-study.md` during skill slimming.

## Provenance & Verification Notes

- Re-verified 2026-11-05 against `clockworklabs/SpacetimeDB` commit `620838f` (v2.14.1), vendor posts, Tokio 1.54.1 source, and crates.io.
- All TPS/latency figures are vendor/author/3p-reported and were not independently reproduced.
- Labels: `[vendor]` = company behind system; `[author]` = single author/project; `[3p]` = third party; `[source]` = read in project source/docs.

## External URLs & Citations

### Contention Math, Thread-per-Core, Morsels & Runtimes
- SpacetimeDB "Ok, but does it scale?" (2026-09-03): https://spacetimedb.com/blog/how-does-spacetime-scale
- SpacetimeDB "Let's talk benchmarks" (2026-05-14): https://spacetimedb.com/blog/benchmarking
- Justin Jaffray, "The death of thread per core" (2025-10-20): https://buttondown.com/jaffray/archive/the-death-of-thread-per-core/
- Leis et al., Morsel-Driven Parallelism (SIGMOD 2014): https://db.in.tum.de/~leis/papers/morsels.pdf
- DuckDB parallel aggregation: https://duckdb.org/2022/03/07/aggregate-hashtable.html
- c410-f3r Tokio/smol/glommio benchmark (2026): https://c410-f3r.github.io/thoughts/work-stealing-vs-executor-per-thread-evaluating-different-http-server-workloads-with-tokio-smol-and-glommio/
- Apache Iggy thread-per-core io_uring / compio (2026-02-27): https://iggy.apache.org/blogs/2026/02/27/thread-per-core-io_uring/
- PulseBeam moving to thread-per-core with Tokio `LocalRuntime` (2026-07-10): https://pulsebeam.dev/blog/moving-to-thread-per-core
- TigerBeetle I/O post (2022-11-23): https://tigerbeetle.com/blog/2022-11-23-a-friendly-abstraction-over-iouring-and-kqueue/
- TigerBeetle no dynamic memory (2022-10-12): https://tigerbeetle.com/blog/2022-10-12-a-database-without-dynamic-memory/
- TigerBeetle performance docs: https://docs.tigerbeetle.com/concepts/performance/
- TigerBeetle requests docs: https://docs.tigerbeetle.com/coding/requests/

### Tokio Internals & Async Pitfalls
- jimblandy context-switch suite: https://github.com/jimblandy/context-switch
- Tokio spawning tutorial: https://tokio.rs/tokio/tutorial/spawning
- Forum `join!` vs sequential `.await` (fibo(29)): https://users.rust-lang.org/t/when-join-is-slower-than-awaiting-on-multiple-tokio-tasks-how-so/106971
- Alice Ryhl, async blocking: https://ryhl.io/blog/async-what-is-blocking/
- Tokio preemption / coop budget: https://tokio.rs/blog/2020-04-preemption
- ScyllaDB async Rust in practice: https://www.scylladb.com/2022/01/12/async-rust-in-practice-performance-pitfalls-profiling/
- Rain / sunshowers, cancelling async Rust: https://sunshowers.io/posts/cancelling-async-rust/
- Oxide RFD 609 (Futurelock): https://rfd.shared.oxide.computer/rfd/0609
- Tonbo, async Rust & io_uring drop-to-cancel: https://tonbo.io/blog/async-rust-is-not-safe-with-io-uring
- Tokio console announcement: https://tokio.rs/blog/2021-12-announcing-tokio-console
- Tokio `test-util` PR #5513: https://github.com/tokio-rs/tokio/pull/5513

### Serialization & JIT
- rust_serialization_benchmark (2026-10-05): https://github.com/djkoloski/rust_serialization_benchmark
- rkyv zero-copy deserialization: https://github.com/rkyv/rkyv/blob/master/book_src/zero-copy-deserialization.md
- rkyv feature comparison: https://github.com/rkyv/rkyv/blob/master/book_src/feature-comparison.md
- Arrow FAQ: https://arrow.apache.org/faq/
- Iggy zero-copy deserialization (2025-05-08): https://iggy.apache.org/blogs/2025/05/08/zero-copy-deserialization/
- serde `#[serde(borrow)]` on `Cow` (#1852): https://github.com/serde-rs/serde/issues/1852
- regex#325 (DFA / Cranelift): https://github.com/rust-lang/regex/issues/325
- HyPer PVLDB 2011 paper: https://www.vldb.org/pvldb/vol4/p539-neumann.pdf
- Wasmtime fast compilation: https://docs.wasmtime.dev/examples-fast-compilation.html
- PEP 744 (CPython JIT): https://peps.python.org/pep-0744/
- Copy-and-patch paper: https://fredrikbk.com/publications/copy-and-patch.pdf
- Cranelift README: https://github.com/bytecodealliance/wasmtime/blob/main/cranelift/README.md

### Production Case Studies
- Cloudflare DNS cache memory optimization (2026-08-27): https://blog.cloudflare.com/dns-cache-memory-optimization-1111/
- Cloudflare Big Pineapple intro (2023-02-28): https://blog.cloudflare.com/big-pineapple-intro/
- Cloudflare Pingora proxy: https://blog.cloudflare.com/how-we-built-pingora-the-proxy-that-connects-cloudflare-to-the-internet/
- Cloudflare Pingora 1% hunt: https://blog.cloudflare.com/pingora-saving-compute-1-percent-at-a-time/
- Cloudflare trie-hard: https://github.com/cloudflare/trie-hard
- Cloudflare pingora-limits count-min sketch: https://github.com/cloudflare/pingora/blob/1adcb3815b70d6594379db044b5aa67f9bc1af76/pingora-limits/src/estimator.rs
- Cloudflare how Pingora keeps count: https://blog.cloudflare.com/how-pingora-keeps-count
- Cloudflare ecdysis graceful restarts: https://blog.cloudflare.com/ecdysis-rust-graceful-restarts/
- Cloudflare saving 100 TB with math (ketama v2): https://blog.cloudflare.com/saving-100-tb-of-ram-with-math/
- Cloudflare `PointV2`: https://github.com/cloudflare/pingora/blob/1adcb3815b70d6594379db044b5aa67f9bc1af76/pingora-ketama/src/lib.rs
- GitHub Blackbird code search: https://github.blog/engineering/the-technology-behind-githubs-new-code-search/
- Zed project search (`select_biased!`): https://zed.dev/blog/nerd-sniped-project-search
- Zed rope optimizations: https://zed.dev/blog/zed-decoded-rope-optimizations-part-1
- ast-grep tree-sitter Rust rewrite: https://ast-grep.github.io/blog/tree-sitter-rust-rewrite
- Discord Go to Rust: https://discord.com/blog/why-discord-is-switching-from-go-to-rust
- Discord trillions of messages: https://discord.com/blog/how-discord-stores-trillions-of-messages
- Figma memory optimizations in Rust: https://www.figma.com/blog/supporting-faster-file-load-times-with-memory-optimizations-in-rust/
- uv cache tiers: https://astral.sh/blog/uv
- Red Hat io_uring network I/O: https://developers.redhat.com/articles/2023/04/12/why-you-should-use-iouring-network-io
- liburing issue #536 (epoll vs io_uring): https://github.com/axboe/liburing/issues/536
- Turso io_uring O_DIRECT: https://frn.sh/io-uring/
- glommio README: https://github.com/glommio/glommio#readme
- monoio async rent: https://github.com/bytedance/monoio/blob/2a6dca134b90081db2e2b20e1e050fceda276859/docs/en/why-async-rent.md
- zero-copy sendfile/splice: https://segflow.github.io/post/zero-copy-sendfile-splice/
- Tensorlake kTLS + splice: https://www.tensorlake.ai/blog/near-zero-overhead-sandbox-networking
- `std::io::copy`: https://doc.rust-lang.org/std/io/fn.copy.html
- `rustls/ktls`: https://github.com/rustls/ktls
- Linux `MSG_ZEROCOPY`: https://docs.kernel.org/networking/msg_zerocopy.html
- rustls perf arm64 (2024-10-31): https://rustls.dev/perf/2024-10-31-arm64/
- rustls performance (memorysafety.org): https://www.memorysafety.org/blog/rustls-performance/
- rustls threading (2024-11-28): https://rustls.dev/perf/2024-11-28-threading/
- rustls PR #2193 (`TicketRotator`): https://github.com/rustls/rustls/pull/2193
- rustls PR #1448 (`CryptoProvider`): https://github.com/rustls/rustls/pull/1448
- rustls 26Q1 performance: https://www.memorysafety.org/blog/26q1-rustls-performance/
- wgpu arcanization: https://gfx-rs.github.io/2023/11/24/arcanization.html
- wgpu v22.0.0 release: https://github.com/gfx-rs/wgpu/releases/tag/v22.0.0
- wgpu PR #5910: https://github.com/gfx-rs/wgpu/pull/5910
- Bevy 0.14 executor scheduling: https://github.com/bevyengine/bevy-website/blob/a5017eb70f8d236c749c50ba204e084276249001/release-content/0.14/release-notes/11906_Run_the_multithreaded_executor_at_the_end_of_each_system_t.md

---

## Merged Case-Study Essays

### 1. SpacetimeDB (`clockworklabs/SpacetimeDB` @ `620838f`, v2.14.1) & TigerBeetle

- **Contention math**: ~3 µs single-core critical section → ~300k TPS on a hot key vs ~1 ms distributed → ~1k TPS (300×). With 1% contending transactions and 1 ms commits, any cluster caps at `(1/1ms)/1% = 100k TPS` regardless of core count. Cluster beats single core only with no contention AND >$3,600/month spend.
- **Execution model**: `SingleThreadedExecutor` (`crates/core/src/util/jobs.rs:17-30, 308-356`), each DB is an actor on its own OS thread driving a Tokio `LocalSet` via shared runtime `Handle`. All state behind `Arc<RwLock<CommittedState>>` (`datastore.rs:71`). Early MVCC parallel execution was built, measured, and removed (~$1m detour). Commit does early lock release: enqueues durability while holding write lock, then downgrades write→read (`MutTxId::commit_downgrade_and_then`, `mut_tx.rs:2944-2982`; `RelationalDB::commit_tx_downgrade`, `relational_db.rs:948-962`) so subscription evaluation sees committed state alongside readers.
- **Core partitioning**: `CoreReservations` (`startup.rs:195-264`): 2 IRQ cores, then 1/8 DBs, 4/8 Tokio workers, 1/8 rayon (rounded up); leftovers = Tokio blocking cores on Linux. Pinning requires `>=10` cores + non-default `core-pinning` feature (`startup.rs:331-343`); non-macOS (`#[cfg(not(target_os = "macos"))]`, `thread_scheduling.rs:7-18`). Live migration via `LoadBalanceOnDropGuard` (`util/jobs.rs:161-209`).
- **Storage & serialization**: 64 KiB pages (`PAGE_SIZE`, `indexes.rs:28`), 64 B headers, O(1) freelist (`page.rs`); var-len >16 granules spill to content-dedup blob store (`var_len.rs:255`). Page pool default 128 pages = 8 MiB (`page_pool.rs:45-48`). jemalloc with `prof:true,prof_active:false,lg_prof_sample:19` (`standalone/src/main.rs:44-60`). `StaticLayout` precomputes `copy_from_slice` runs for fixed BSATN rows (`static_layout.rs:1-23`). `hashbrown`+`ahash`+`nohash_hasher`+`SmallVec`.
- **Durability**: `request_durability` enqueues closure on bounded `async_channel` (`send_blocking`, cap 4×4096, `local.rs:55-60,357-360`); background actor drains via `recv_many`, writes on `spawn_blocking`, one `flush_and_sync` per batch, publishes durable offset on `watch` (`local.rs:269-345`). `confirmedReads(true)` default. Broadcast uses `AdaptiveUnboundedReceiver` (25 µs → 200 µs linger); `BsatnRowListBuilderPool::try_put` refcount-shares encoded update buffers across subscribers.
- **Engines & negative results**: Sync wasmtime (v39) for main-lane reducers, async only for suspending ops; 2 MiB fiber stacks pooled in `ArrayQueue`. Embedded V8 (`v8 = "=145.0.0"`) runs TypeScript module (303,920 TPS headline). No first-party SIMD (`core::arch`/`std::arch`/`std::simd`/`target_feature`) and no `io_uring` in Rust crates (`varint-simd` deferred). Rayon only on initial subscription `execute_plans` and large WS encoding; removed from incremental updates (`eval_updates_sequential`). Release profile: `opt-level=3`, `lto="thin"`, `codegen-units=16`, `overflow-checks=false`.
- **Benchmarks**: 14900K (24 vCPU): 303,920 ± 4,712 TPS (TS α=1.5), 265,541 ± 940 TPS (Rust), 279,025 ± 4,763 TPS (TS α=0); p50 8.08 / p99 12.9 ms (α=0), 7.39 / 11.7 ms (α=1.5). Comparators (α=0): Bun+Postgres 10,730, Node+Postgres 9,905, CockroachDB 5-node 4,253. CI gate: 4 index-scan reducers median of 31 runs < 100 µs; `iai-callgrind` fork. Cloud closed-source.
- **TigerBeetle contrast**: Single-threaded-per-replica event loop over hand-written `io_uring`/kqueue/IOCP; zero dynamic allocation after startup; 128 B cache-line-aligned structs; ~8,189–8,190 events/request; max 1 in-flight request/client; Direct I/O with own page cache; LMAX single-writer; batching + consensus once per batch; deterministic simulation testing.

### 2. Production Case Studies (8 Studies)

1. **Cloudflare 1.1.1.1 DNS cache**: 250B+ entries. Five layout changes cut 953 → 420 B/entry (-56%), inserts +43% (625k→893k/s), lookup -19% (828→670 ns), ~100 TB freed: (1) `Vec`/`String` → `Box<[T]>`/`Box<str>`; (2) merge sub-lists with `u16` offsets + bitflags (check `-Zprint-type-sizes`); (3) elide key-derived fields (`Option<Box<Name>>`); (4) box only rare-huge enum variants (NAPTR 136 B vs A 4 B / AAAA 16 B); (5) pack hot immutable payload into one length-prefixed `Box<[u8]>` via reusable scratch buffer, `memcpy` on read (-5% lookup, +13% insert).
2. **Cloudflare Pingora**: Work-stealing Tokio threads share connection pools across workers (unlike nginx per-worker processes): >1T req/day, -70% CPU, -67% RAM, origin reuse 87.1% → 99.92%. `trie-hard`: iterate small request headers (10–30) against large static list (100+) instead of reverse (3.65 → 1.53 µs; contiguous trie 0.93 µs; 1.71% → 0.34% CPU). `pingora-limits` lock-free count-min sketch: 10 ns (1t) / 212 ns (8t) / 26 KB vs `Mutex<HashMap>` 51 ns / 1505 ns / 53 MB and `DashMap` 43 ns / 212 ns / 36 MB. `ecdysis`: `fork`+`execve` passing listener fds over pipe, no `SO_REUSEPORT`.
3. **GitHub Blackbird**: 115 TB code, 15.5B docs, ~100 ms p99/shard. Shard by Git blob hash (dedup 115 TB → 28 TB unique → 25 TB index); delta ingest ordered by MinHash/HLL + approx MST (90% delta benefit); dynamic sparse ngrams.
4. **Zed project search**: `select_biased!` so rare expensive match confirmation runs before cheap file scanning: first-match latency 16.8 s → 32 ms (~524×), total time 16.8 → 13.96 s. Contrast: rope micro-opt 57× vs macro "up to 70%".
5. **Component ≠ system**: `ast-grep` +29.7% parser initially slowed app (per-parser VM arena reservations) & 1.04 GiB → 91.2 MiB peak; Discord Go GC scanned whole LRU every 2 min (coupling cache size to tail latency; Rust fixed all 3; request coalescing on ScyllaDB migration 177→72 nodes); Figma flat sorted vec beat `BTreeMap<u16, ptr>` (-20–25% RAM, -20% p99), but stuffing ID in 16 spare pointer bits yielded ~5% RSS vs 20% theoretical (`RSS != allocated`).
6. **Cache tiers & kernel boundary**: `uv` global cache + hardlinks/CoW (8–10× cold, 80–115× warm). Ketama v2 ring: `CV = sqrt((N-1)/(Nk+1))`, cut hashes 90%, 6-byte `PointV2([u8; 6])` (-25% RAM). `io_uring`: batch `io_uring_enter` (4001→79); disputed 64 B streaming epoll vs io_uring (1565k vs 506k QPS); `O_DIRECT` removes kernel readahead (Turso 32-page readahead cut 196k→16k IOPS, still lost TPC-H Q6 8.55s vs 3.02s); glommio needs ≥512 KiB `memlock`; completion I/O requires owned buffers. Preserve `sendfile`/`copy_file_range` (`std::io::copy`). kTLS + `splice`: deleting L7 hop gave 1.12→2.07 GB/s, kTLS+splice added 2.07→2.50 GB/s. `MSG_ZEROCOPY` only >10 KB.
7. **rustls**: Ciphers within 0.2% (2264–2268 MB/s) → framing/copies decide. API extra copy cost 7–17% receive; jemalloc >2× send throughput vs glibc; `TicketSwitcher` Mutex → `TicketRotator` RwLock; `&'static dyn CryptoProvider` free at provider boundary. CI: instruction counts + Cachegrind diffs on bare metal.
8. **wgpu arcanization**: Hold registry lock only to `Arc::clone` resource, read outside lock (Bevy shadow pass -45% frame time).
