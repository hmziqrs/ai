---
name: rust-fast-architecture
description: "Architecture-level speed for Rust services: contention math, single-writer actors, group commit, sharding vs morsel-driven parallelism, Tokio LocalRuntime vs compio, Tokio tuning, zero-copy formats, and JIT rules. Not for wire tuning or storage engines."
---

# Rust Fast Architecture — service-level speed

Whole-service throughput ceilings are set by architecture, not instruction tuning. SpacetimeDB reaches ~300k TPS on one 24-vCPU 14900K with **no first-party SIMD and no `io_uring`** by eliminating the server↔DB round trip (~200 µs → ~100 ns), using single-writer actors, fixed-layout page stores (`memcpy` serialization), write-behind group commit, and pooling. TigerBeetle goes further: one thread per replica, zero dynamic allocation after startup, and batching instead of intra-replica parallelism.

## Routing

- Profiling, PGO/BOLT, release hygiene, unclear lever → `rust-superopt`
- SIMD crates / vector kernels → `rust-simd-crates` / `rust-simd-kernels`
- Rayon, core pinning mechanics, NUMA, false sharing, concurrent maps, channels → `rust-parallel-cache`
- Wire stack (hyper/tonic/h2, reqwest/ureq, protobuf/CBOR/msgpack) → `rust-service-comms`
- Embedded storage engines (fjall/redb/LMDB/SQLite, fsync, LSM) → `rust-embedded-storage`

## Step 0 — Contention math

The ceiling on a contended key is `1 / critical_section_length`:
- A ~3 µs single-core critical section admits **~300,000 TPS** vs **~1,000 TPS** for a ~1 ms distributed critical section (300×).
- With **1% contending transactions** and 1 ms commits, any cluster is capped at `(1 / 1 ms) / 1% = 100,000 TPS` regardless of core count.

Measure where the lock is and how long it is held before sharding or adding lock striping.

## Central decision: single-writer vs MVCC vs sharding vs morsel-driven

| Pattern | Use when | Key mechanics & caveats |
|---|---|---|
| **Single-writer per shard** | Hot-key contention, µs transactions | One actor/OS thread (`Arc<RwLock<State>>`); avoids MVCC/lock-striping overhead |
| **Share-nothing / sharding** | Naturally partitioned keys, tail SLOs | Avoid `RefCell` across `.await`; use `left-right`/`DashMap` metadata for shared state |
| **Morsel-driven (no shard)** | Analytical queries, skewed CPU scans | ~100k-tuple morsels, lock-free self-dispatch, NUMA-local steal, radix-partition >10k rows |

## Transferable architectural techniques

1. **Early lock release**: capture an immutable snapshot or event under the write lock and evaluate subscriptions outside it. Use write→read downgrade only if the evaluation needs a shared view under the same guard. The next writer waits until that guard drops. Define whether subscribers see accepted or durable state.
2. **Write-behind group commit**: reserve capacity on a bounded queue before locking (e.g. Tokio `Sender::reserve().await`). Assign the sequence and enqueue with `Permit::send` in the synchronous ordered section. Cancellation before acceptance leaves state untouched. After acceptance the writer owns completion. Drain batches in a background actor, move blocking I/O off the executor, and publish the durable offset only after sync succeeds. Acknowledge through that offset and propagate writer failure to waiters. Test a saturated queue and sync failure.
3. **Partition cores by class (workload-dependent heuristic)**: e.g., reserve IRQ cores (2), then split DB (1/8), Tokio worker (4/8), and rayon (1/8) according to your CPU profile; pin only on large core counts (e.g., ≥10 cores—measure first) and never on macOS.
4. **Keep async/fibers off the fast path**: run hot reducers synchronously; reserve async engines for suspending ops and pool 2 MiB fiber stacks in a `crossbeam::ArrayQueue`.
5. **Precompute layouts, then `memcpy`**: precompute fixed-row offsets (`StaticLayout`) to turn serialization into `copy_from_slice` runs. For write-once caches, use `Box<[T]>`/`Box<str>`, pack `u16` offsets + bitflags, box only rare-huge enum variants, or pack immutable payloads into one length-prefixed `Box<[u8]>` via a reusable scratch buffer (Cloudflare: 953 → 420 B/entry).
6. **Batching & refcount fanout**: tune the batching window against the latency budget and share one encoded buffer across subscribers. Give each client a bounded queue, and decide whether saturation drops a replaceable update or disconnects a client that must replay or resync. Apply that policy outside the state lock.
7. **Pool hot allocations & identity-hash**: use 64 KiB page freelists, pooled 4 KiB `BytesMut`, `jemalloc` (`prof:true,prof_active:false`), `nohash_hasher` for integer keys, and `SmallVec`.
8. **Colocate compute & share by `Arc::clone`**: move logic into the data process (200 µs → 100 ns) and hold registry locks only long enough to `Arc::clone` the handle (wgpu arcanization: -45% frame time), reading outside the lock.
9. **Determinism & priority polling**: keep I/O, clocks, and RNG out of handlers for deterministic simulation testing; use `select_biased!` when rare expensive confirmation can be starved by cheap scanning (Zed: 16.8 s → 32 ms first-match).

### Verification for canceled or retried writes

- Persist enough request identity and result information to deduplicate a retry after restart. The same ID and payload reuse the accepted result or wait for its completion. A different payload with the same ID is a conflict. Make the retention window explicit if IDs expire.
- If append or sync fails, stop admission and notify waiters that the outcome is uncertain until replay. An I/O error cannot prove the record is absent. Do not advance the durable offset, emit durable-only events, or report a definitive rollback without recovery evidence.
- With a controllable writer, fill the admission queue and cancel one waiter before acceptance, then cancel another after enqueue. Assert the first leaves no state and the second commits once. Replay repeated IDs, fail the sync, and stall a subscriber to verify acknowledgments and publishers behave independently. Measure queue wait, sync time, end-to-end p99 and progress of fast subscribers at the same offered load.

### Contrast: SpacetimeDB vs TigerBeetle

| Dimension | SpacetimeDB | TigerBeetle |
|---|---|---|
| Serialization unit | 1 DB = 1 actor thread + `RwLock` | 1 replica = 1 event-loop thread, no locks |
| I/O & memory | Tokio + write-behind group commit; jemalloc + pools | Hand-written `io_uring`/kqueue/IOCP + Direct I/O; zero alloc after startup |
| Batching | Group commit + adaptive linger (25→200 µs) | ~8,189–8,190 events/req; max 1 in-flight req/client |

### Additional production takeaways
- **Iterate small against large**: Pingora's `trie-hard` inverted header matching (iterate 10–30 request headers against 100+ static names: 3.65 → 1.53 µs, 0.93 µs with contiguous trie).
- **Probabilistic pre-filtering**: `pingora-limits` lock-free count-min sketch (10 ns / 26 KB vs `Mutex<HashMap>` 51 ns / 53 MB) filters before exact state.
- **Provider-boundary dispatch**: `rustls` saw `&'static dyn CryptoProvider` free at the provider boundary while keeping static dispatch inside per-byte kernels; moving `TicketSwitcher` from `Mutex` to `RwLock` (`TicketRotator`) removed 80-core handshake contention.
- **Content-hash sharding & graceful restarts**: GitHub Blackbird shards by Git blob ID for automatic dedup (115 TB → 25 TB index); Pingora `ecdysis` uses `fork`+`execve` passing listener fds over a pipe (no `SO_REUSEPORT`).
- **Component ≠ system**: `ast-grep` (+29.7% parser) initially slowed the app via per-parser VM arena reservations; Discord's Go GC scanned the whole LRU every 2 min (coupling cache size to tail latency); Figma's `BTreeMap` → sorted `Vec` cut ~20–25% RAM, while bit-packing pointers saved only ~5% RSS vs 20% theoretical (`RSS != allocated`).

## Async-runtime chooser

| Runtime | Use when | Notes |
|---|---|---|
| **Tokio** (multi-threaded) | Default general services | No shard-affinity requirement |
| **Tokio `LocalRuntime`** (1/thread) | Thread-per-core sharding without exotic runtimes | Stable since Tokio 1.51; incompatible with `LocalSet` |
| **Tokio `current_thread` + `LocalSet`** | Same shape on Tokio <1.51, or per-tenant actors on shared runtime | Stable |
| **compio** | `io_uring` file/fsync-heavy paths at scale | Actively shipping (verify crate version/status); boxes each I/O request (`kimojio` = Linux-only alt) |
| **glommio / monoio / tokio-uring** | Avoid for new designs | Dormant or stale releases at survey time (verify current maintenance status; `glommio` fork/stopgap only) |

```rust
let rt = tokio::runtime::Builder::new_current_thread()
    .enable_all().build_local(tokio::runtime::LocalOptions::default()).unwrap();
rt.block_on(async move {
    let state = std::rc::Rc::new(shard_id); // !Send per-shard state
    tokio::task::spawn_local(async move { *state + 1 }).await.unwrap()
});
// On Tokio <1.51: Builder::new_current_thread().enable_all().build() + LocalSet::new().block_on(&rt, fut)
```

### Tokio tuning & cancellation
- Keep `<10–100 µs` between `.await`s: CPU → `rayon`, sync I/O → `spawn_blocking` (512-thread cap), forever tasks → `std::thread`. Never `block_on` inside async or `block_in_place` on `current_thread`.
- Coop budget is 128 ops/tick; `BufReader`/`BufWriter` avoids unbuffered syscall overhead; `watch`/`broadcast` wake *all* waiters.
- **Cancel safety**: check the concrete API. Tokio `mpsc::Receiver::recv`, `AsyncReadExt::read`, and `TcpListener::accept` are cancellation-safe. `read_exact` and `write_all` can make partial progress before a cancelled attempt. Track progress with a persistent buffer or cursor. Pending lock/acquire/reserve futures lose queue position when cancelled. Dropping an `io_uring` future may leave kernel I/O pending, so follow the runtime's buffer-ownership contract.
- Diagnose with `tokio-console`; keep `test-util` out of release deps.

## Parse vs zero-copy & JIT rules

Size/latency ratios below are workload-specific reference points on `log`-shaped payloads; measure on your own schema and crate versions.

| Format | Best when | Key tradeoffs |
|---|---|---|
| **`postcard` / `bitcode`** | Small messages, full consumption | Smallest wire (725/704 KB vs `rkyv` 1011 KB on `log`); `postcard` is `#![no_std]` |
| **`rkyv`** | Large Rust payloads, small slice read | ~1.25 ns unvalidated access; needs 16 B alignment, upfront validation (329–460 µs) for untrusted input, no schema evolution |
| **`Arrow IPC`** | Columnar analytics, `mmap` | Zero-copy IPC; `arrow-ipc` validates on read unless `unsafe` opt-in |
| **`capnp`** | Cross-language + schema evolution | Validates on demand (64–94 ns access); no Rust buffer mutation |

- **`serde` borrowing**: a bare `&'a str` errors at runtime on escaped strings; use `Cow<'a, str>` with `#[serde(borrow)]` (without it, `Cow` always allocates).
- **Kernel boundary**: batch `io_uring_enter` calls, restore application readahead under `O_DIRECT`, and preserve `sendfile`/`copy_file_range` (`std::io::copy`). `MSG_ZEROCOPY` only pays off above ~10 KB writes.
- **JIT**: specialize at runtime only when `compile_cost / expected_runs << (generic_time - specialized_time)` and dispatch dominates. Prefer AOT + cache or vectorized/DFA interpreters first; use **copy-and-patch** / `dynasmrt` for startup latency or **Cranelift** (~10× LLVM compile speed) for optimizing tiers.

## Discipline

- Label vendor/case-study numbers as reported; none are independently reproduced.
- Adopt fixes in contention-math order: shrink critical section → move I/O out → partition, pool, precompute.
- Re-benchmark after each change; runtime/architecture wins are workload-specific.
- Component wins do not automatically transfer to system wins: measure end-to-end RSS and tail latency, not isolated microbenchmarks.
