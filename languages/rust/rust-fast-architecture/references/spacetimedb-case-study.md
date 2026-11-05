# SpacetimeDB case study — how an extremely fast Rust system actually works

Evidence base, re-verified 2026-11-05: the posts
["Ok, but does it scale?"](https://spacetimedb.com/blog/how-does-spacetime-scale)
(2026-09-03) and ["Let's talk benchmarks"](https://spacetimedb.com/blog/benchmarking)
(2026-05-14), plus **direct inspection of a shallow clone of
clockworklabs/SpacetimeDB at `620838f` (2026-11-05, workspace version 2.14.1)**. All
`file:line` citations refer to that commit and will drift — re-derive before quoting,
or search by the symbol names given. All TPS/latency numbers are **vendor-published,
not independently reproduced**.

## 1. The thesis: contention math

(SpacetimeDB's published reasoning, not a measurement by this research.)

- A ~3 µs single-core critical section admits ~300,000 TPS on a hot key; a
  ~1 ms distributed critical section admits ~1,000 TPS — the post frames the
  single-threaded option as 300× more "scalable" on that key.
- With 1% contending transactions and 1 ms commits, any horizontally scalable
  cluster is capped at `(1/1ms)/1% = 100,000 TPS` regardless of core count.
- Horizontal scalability is "primarily a property of the workload"; a cluster
  beats single-core throughput only with no contention AND >$3,600/month spend, on
  the post's own overhead model.

## 2. Execution model

- Each database is an actor on **its own OS thread driving a Tokio `LocalSet`** —
  `SingleThreadedExecutor`, `crates/core/src/util/jobs.rs:17-30` and `:308-356`. The
  thread enters and calls `block_on` through a `Handle` to the **shared** runtime, so
  this is not one Tokio runtime per thread, and with pinning several database threads
  may share a core.
- All state behind **one `Arc<RwLock<CommittedState>>`** —
  `crates/datastore/src/locking_tx_datastore/datastore.rs:71`.
- **Early MVCC-based parallel execution was measured and removed** —
  single-threaded "flat out outperformed"; they estimate the lesson cost over
  $1m. The single most important negative result in the codebase.
- Commit does **early lock release**: durability is enqueued *while the write
  lock is still held*, then the lock is **downgraded write→read** —
  `MutTxId::commit_downgrade_and_then`,
  `crates/datastore/src/locking_tx_datastore/mut_tx.rs:2944-2982`, called from
  `RelationalDB::commit_tx_downgrade`, `crates/engine/src/relational_db.rs:948-962`.
  Subscription evaluation runs on the resulting read transaction, so it sees exactly
  the committed state and coexists with other readers; a writer still waits for
  that read guard to drop (it is a parking_lot `RwLock`).

## 3. Threading and core partitioning

- `CoreReservations` partitions cores by thread class — **2 IRQ cores first, then of
  the rest databases 1/8, tokio workers 4/8, rayon 1/8**, each rounded up
  (`crates/core/src/startup.rs:195-264`). Leftover cores become Tokio's blocking cores
  on Linux (`:281-288`). A vestigial doc comment still mentions "OS cores", but there
  is no such field.
- Pinning engages only when **≥10 cores** and the **non-default
  `core-pinning` feature** is enabled — `startup.rs:331-343`. Core and standalone both
  define the feature (`crates/core/Cargo.toml:128`, `crates/standalone/Cargo.toml:25`)
  and neither enables it by default; no build config in the repo turns it on, so
  whether *their production builds or published benchmarks* pin is unconfirmed.
- Pinning is **non-macOS, not Linux-only**: `apply_compute_thread_hint`
  (`crates/core/src/util/thread_scheduling.rs:7-18`) is `#[cfg(not(target_os = "macos"))]` —
  it pins on Linux, Windows and BSDs. Only the tokio blocking-core CpuSet
  handling is Linux-specific. (macOS has no user-space core pinning at all —
  see the rust-parallel-cache skill for that platform's QoS-only reality.)
- A doc comment on `get_core_ids` says "less than 8" cores while the code checks ≥10 —
  follow the code.
- Rayon runs as a **pinned global pool with the Tokio handle entered**; the comment at
  `startup.rs:416` warns that rayon threads must never actually block.
- With pinning on, databases round-robin onto cores with **live migration** for load
  balancing: when an executor is dropped, `LoadBalanceOnDropGuard` calls `deallocate`
  (`util/jobs.rs:161-209`), which steps the round-robin pointer back and moves one
  thread from that core onto the freed core. That is the ring's boundary core, not a
  measured "busiest" core. Younger threads move more often than older ones.

## 4. Storage: the paged row store

- Custom in-memory paged store: **64 KiB pages** (`PAGE_SIZE`,
  `crates/table/src/indexes.rs:28`) with 64-byte headers (`:33`); fixed-length row
  section + variable-length granule section with **O(1) freelist** recycling
  (`crates/table/src/page.rs`).
- Var-len objects >16 granules spill to a **content-deduplicating blob store**
  (`OBJECT_MAX_GRANULES_BEFORE_BLOB`, `crates/table/src/var_len.rs:255`).
- Indexes: B-tree and hash, each with unique variants, plus **direct unique indexes**
  whose keys are positions in a `Vec`, all specialized by key type
  (`crates/table/src/table_index/`).
- **jemalloc** as global allocator on non-MSVC targets, with
  `prof:true,prof_active:false,lg_prof_sample:19`: profiling is built in but off until
  an internal endpoint enables it, then samples every 512 KiB
  (`crates/standalone/src/main.rs:44-60`).
- **Page pool code default: 128 pages of 64 KiB = 8 MiB**
  (`crates/table/src/page_pool.rs:45-48`). Follow that: the same function's doc comment
  says 1 page, and the `--page_pool_max_size` help text says 8 GiB.

## 5. Serialization = memcpy

- For row types with a fixed BSATN length, a **`StaticLayout` precomputed per row
  type** reduces BFLATN↔BSATN conversion to a **series of `copy_from_slice` calls** that
  skip padding — two in the module's `(u64, u64, u32, u64)` example,
  `crates/table/src/static_layout.rs:1-23`. Variable-length columns and sums whose
  variants have different unpadded lengths use the general path.
- **BSATN** encodes primitives as fixed-width little-endian, strings with a `u32`
  length prefix, and **no field names** (docs: `00300-bsatn.md`) — the wire format is
  designed so encoding is a copy, not a parse, wherever a layout applies.

## 6. Maps and collections

- Maps are hashbrown+ahash with **identity hashing for integer keys**
  (`nohash_hasher`, `crates/data-structures/src/map.rs`); `SmallVec` everywhere. Skip
  work (hashing, heap allocation) that the data shape lets you skip.

## 7. Durability: write-behind group commit

- Commit **enqueues a closure on a bounded `async_channel` inside the critical
  section** (`request_durability`, `crates/engine/src/durability.rs`; `append_tx`,
  `crates/durability/src/imp/local.rs:357-360`) and returns. The enqueue is
  `send_blocking`, and capacity defaults to 4 × the 4096 batch capacity (`:55-60`), so
  a full queue stalls the committer: backpressure, inside the lock.
- A background actor drains with `recv_many`, builds and writes the batch on
  `spawn_blocking`, issues **one `flush_and_sync` per batch**, and publishes
  the durable offset on a `watch` channel — `local.rs:269-345`.
- Write acks and results are held until persisted unless the client opts out, per the
  benchmark post; the scaling post names `confirmedReads(true)` as the default. That is
  why write-behind here does not mean losing acknowledged writes.
- Snapshots (`crates/snapshot`): on-disk snapshots of committed state at a
  transaction offset, so restart replays only the commitlog suffix.
- Broadcast path uses an **`AdaptiveUnboundedReceiver`**
  (`crates/core/src/util/adaptive_recv.rs`) with a **25 µs baseline linger doubling to
  200 µs** while work keeps arriving
  (`crates/core/src/subscription/module_subscription_manager.rs:1763-1764`).
- **Fanout**: `BsatnRowListBuilderPool::try_put`
  (`crates/core/src/subscription/row_list_builder_pool.rs:66`) reclaims a `BytesMut` only
  on the **last** client, because encoded update buffers are **refcount-shared
  across clients** subscribing to the same query — encode once, fan out by
  refcount.

## 8. Execution engines (wasmtime and V8)

- **Separate sync wasmtime engine** so main-lane reducers avoid fiber
  overhead; the async engine is reserved for genuinely suspending operations
  (`crates/core/src/host/wasmtime/mod.rs:90-102`). **wasmtime at major version 39**
  (`Cargo.toml:385`), cranelift `OptLevel::Speed`.
- Fiber stacks (**2 MiB**) pooled via a crossbeam `ArrayQueue` on Unix
  (`host/wasmtime/pooling_stack_creator.rs:8,83`); `BytesMut` builders of 4 KiB pooled
  with a 1024-buffer / 4 MiB cap.
- **A second execution engine: an embedded V8 host** for JavaScript modules
  (`crates/core/src/host/v8/`, `v8 = "=145.0.0"`) — a single main-lane worker
  serializing non-procedure work, plus a bounded pool of exclusive procedure instances;
  each worker owns an isolate and replaces it inline after a trap or heap retirement.
  The headline 303,920 TPS is the *TypeScript module* result, so that benchmark runs
  through V8, not wasmtime. V8 threading work is what the vendor credits for the jump
  from ~100k.
- Energy metering is **pluggable** (`EnergyMonitor`/`FunctionBudget`,
  `core/src/energy.rs`) wrapping `consume_fuel` + epoch interruption — not
  just two wasmtime flags.

## 9. What they DON'T use (negative results)

- **No first-party SIMD and no io_uring in the Rust crates** — re-grepped at `620838f`:
  no `core::arch`, `std::arch`, `std::simd`, `target_feature`, or feature-detection
  macros. Dependencies carry their own (`memchr` in the database logger, `blake3`).
  io_uring exists only as a line in an "Experiment" comment block next to
  `O_DIRECT | O_DSYNC` (`crates/commitlog/src/repo/fs.rs:22-26`).
- **The one SIMD decision in the codebase is a deferral**:
  `crates/commitlog/src/varint.rs:15,19` mentions the `varint-simd` crate as a
  possible future optimization and defers it, since varints usually fit in a byte —
  even at ~300k TPS they do not consider SIMD the lever. (Route SIMD questions to
  rust-simd-crates / rust-simd-kernels; architecture was the multiplier here.)
- Rayon only on the read path — initial subscription `execute_plans` `par_iter`
  (`crates/core/src/subscription/mod.rs:179-186`) and websocket-message encoding of
  large payloads via `spawn_rayon` (`crates/client-api/src/routes/subscribe.rs`) — plus
  wasmtime parallel compilation. **Incremental subscription evaluation had rayon and
  removed it**: `eval_updates_sequential` documents that thread-switching overhead
  outweighed it for the common case of small updates
  (`module_subscription_manager.rs:1342-1345`).
- A shipped guard against accidental O(n) scans: the default-on
  `unindexed_iter_by_col_range_warn` feature.

## 10. Release profile

opt-level 3, thin LTO, codegen-units 16, overflow-checks false (`Cargo.toml:124-132`).
(Release-profile guidance beyond this belongs to rust-superopt.)

## 11. Benchmarks and methodology (all vendor numbers)

Published results use single-node **SpacetimeDB Standalone**, so the source greps above
apply to them. On one Intel 14900K (24 vCPU, the vendor's figure):

- **303,920 ± 4,712 TPS** (TypeScript module, contended α=1.5); **265,541 ± 940 TPS**
  (Rust module); **279,025 ± 4,763 TPS** uncontended (TypeScript). All runs use the same
  TypeScript client.
- **p50 8.08 ms / p99 12.9 ms are the α=0 (uncontended) latencies**; at
  α=1.5 they are 7.39/11.7 ms.
- Comparators at α=0, on the same machine spec: Bun+Postgres 10,730 TPS;
  Node+Postgres 9,905 TPS; CockroachDB on 5 such nodes 4,253 TPS, "did not complete"
  under contention.
- **Caveat on the headline runs**: SpacetimeDB gets 64 clients × 40-deep pipelining
  (the vendor says this simulates 2,560 clients); competitors' official numbers get
  none. A control run at α=0 gives competitors the same pipelining: p50 rose ~40–50×
  while throughput stayed flat or fell, except Supabase (7,362 → 8,875 TPS). The vendor
  reasons about this with Little's Law.
- They published an earlier SQLite benchmark bug (found by Tanay Karnik: the UPDATEs
  never executed; corrected to ~3.2k TPS).
- The vendor names the server↔database round trip as the most significant cause: best
  case 200 µs down to roughly 100 ns in-process, a 2000× gap (≥99.95%).
- Discipline worth copying: criterion microbenches vs an in-tree SQLite
  baseline (`crates/bench`, `rusqlite`); **iai-callgrind instruction-count benchmarks**
  (a clockworklabs fork, `crates/bench/Cargo.toml:91`) for low-variance regression
  detection; a **CI perf gate** (`crates/index-scan-gate/src/main.rs:17-18,63`: 5 warmup
  runs, then each of four index-scan reducers fails CI if its median of 31 runs reaches
  100 µs); Little's Law reasoning; Tracy, Prometheus, and jemalloc pprof wired into the
  server.

## 12. Replication and cloud — proprietary, blog-described only

- SpacetimeDB Cloud is closed source. Pipelined distributed state machine replication
  reportedly matches unreplicated throughput (~300k TPS), with higher latency — not
  verifiable from the open source.
- Planned read replicas get linearizable reads via leader-assigned log
  positions ("the leader's only cost is handing out sequence numbers").
- Planned synchronous inter-database transactions would keep execution single-threaded
  but reintroduce MVCC so other transactions can proceed during the round trip.
- **Roadmap status as of 2026-11-05**: async inter-database communication was slated for
  2026-10-31 and shipped in v2.14.0 (2026-10-30; Rust and TypeScript modules, C#/C++
  later). Tiered storage had the same date but appears in no release notes through
  v2.14.1 (2026-11-04); `crates/table/src/tiered/` exists in the tree but no `mod tiered`
  declaration compiles it in.

Do not present §12 internals as open-source-verifiable facts.

## 13. TigerBeetle — the contrasting sibling

(From TigerBeetle's own posts, docs, and source, checked 2026-11-05; numbers are
vendor/design statements.)

- **Single-threaded-per-replica event loop** over a hand-written
  **completion-style io_uring/kqueue/IOCP dispatcher**. Stated rationale in the
  [2022 I/O post](https://tigerbeetle.com/blog/2022-11-23-a-friendly-abstraction-over-iouring-and-kqueue/):
  simplest code, and "It is also best for determinism… enables us to do Deterministic
  Simulation Testing". The same post says the I/O code was adopted into Bun; Bun's
  current `src/io` no longer contains an `io_linux.zig`.
- **No dynamic allocation after startup**
  ([post](https://tigerbeetle.com/blog/2022-10-12-a-database-without-dynamic-memory/)).
- **128-byte account and transfer structs, cache-line aligned**.
- **Batch limits have moved**: the 2022 post gives 8191 queries per message, leaving room
  for the 128-byte header (8191 × 128 + 128 = 1 MiB). Current
  [performance docs](https://docs.tigerbeetle.com/concepts/performance/) say up to 8,190
  per query and the [requests docs](https://docs.tigerbeetle.com/coding/requests/) list
  8189 events per request. Quote the docs, and do not call other figures wrong.
- **At most one request in flight per client.**
- **Direct I/O with its own page cache**: the design doc describes one copy out of the
  kernel's TCP receive buffer, then zero-copy Direct I/O from protocol to disk. Not
  NIC-to-disk zero copy, and `src/io/linux.zig` shows no use of io_uring registered
  buffers.
- **LMAX-derived core**: strict single-threading enforces the single-writer principle
  and avoids coordinated access; docs say it never stalls on mutex contention.
- Throughput comes from **batching, with consensus cost paid once per batch**. Docs say
  more nodes add reliability, not throughput; data-parallel thread pools inside a replica
  are not part of the design.

### Side-by-side with SpacetimeDB

| Dimension | SpacetimeDB | TigerBeetle |
|---|---|---|
| Unit of serialization | One database = one actor on one thread, one RwLock | One replica = one event-loop thread, no locks |
| I/O model | Tokio + write-behind group commit (std fs, no io_uring) | Hand-written io_uring/kqueue/IOCP, Direct I/O |
| Allocation | jemalloc + heavy pooling (pages, stacks, builders) | No dynamic allocation after startup |
| Batching | Group commit per batch; adaptive linger 25→200 µs | ~8.2k events per request; one request in flight per client |
| Parallelism | Across databases/cores (partitioned, live-migrated) | None inside a replica; batching supplies throughput, replicas supply reliability |
| Determinism | Architectural lever, `crates/dst` simulation-testing crate | A stated reason for the single-threaded I/O loop |
| Engine complexity | wasmtime + V8 hosts | None — no embedded compute engine |

The shared lesson: both systems make **one writer own the data** and avoid paying for
contended threads — SpacetimeDB gets its parallelism across databases, TigerBeetle gets
its throughput across time through batching.
