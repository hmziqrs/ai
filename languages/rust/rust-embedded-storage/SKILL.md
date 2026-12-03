---
name: rust-embedded-storage
description: "Choose and tune embedded storage engines in Rust (fjall, redb, LMDB/heed, SQLite): B-tree vs LSM, per-write durability/fsync semantics, mmap vs pwrite, and LSM fanout/bloom/compression tuning. Not for service architecture or wire formats."
---

# Embedded Storage Engines

Choose and tune durable local state in order: (1) **engine** (B-tree vs LSM vs SQLite), (2) **sync point per write**, (3) **mmap vs pwrite**.

## Routing

- Service-level architecture, sharding, group-commit batching, async runtimes -> `rust-fast-architecture`
- Rayon, thread pinning, NUMA, false sharing, in-memory caches -> `rust-parallel-cache`
- In-RAM succinct/compact structures (roaring, Elias-Fano, MPHF, ART) -> `rust-succinct-structures`
- Profiling/PGO triage -> `rust-superopt` | Wire formats/HTTP/gRPC -> `rust-service-comms`

## Step 0: Decision Order

1. **Engine**: B-tree vs LSM vs SQLite is the hardest choice to reverse later.
2. **Sync point**: pick per write, not per database (`references/durability-fsync.md`).
3. **mmap vs pwrite**: settled by read/write ratio and working-set-in-RAM.

## Engine Chooser

| Engine | Shape | Use when | Watch out |
|---|---|---|---|
| **LMDB (`heed`)** | mmap'd COW B+tree | Read-mostly, working set fits RAM; fastest random reads | Free-list fragmentation can stall `mdb_page_alloc` (ITS#10236). `heed` binds v1 format (`mdb.master`, 0.9.x); `heed3` binds v3 format (`mdb.master3`, LMDB 1.0+ w/ `EncryptedEnv`) |
| **fjall 3.x** | Leveled LSM in Rust | Write-heavy batches/removals, data > RAM | Needs LSM tuning (`references/lsm-tuning.md`); default write only flushes to OS (`Buffer`) |
| **redb 4.x** | COW B+tree, `pwrite` + `sync_data` | Pure-Rust typed KV with explicit sync path; fast individual synced writes | Larger uncompacted files than LMDB/LSMs |
| **SQLite (`rusqlite`)** | Battle-tested B-tree | Reliability trumps raw throughput | Slowest random reads in KV benchmarks |
| **sled** | — | **Do not ship for durability.** Beta (`0.34.7`); README defers to SQLite/RocksDB/LMDB | Ongoing rewrite; not production-ready |

- **B-tree vs LSM (workload- and working-set-dependent)**: B-trees typically win random reads and **individual synced writes**; LSMs typically win **batch writes**, removals, and compacted size—benchmark on your key/value distribution and storage medium.
- **LMDB 1.0** adds opt-in page encryption/checksums, 2PC (`mdb_txn_prepare`), and incremental backup (format v3; dump/reload to migrate from 0.9 v1). `heed` also supports `nested_read_txn`.
- **Niche**: path-shaped metadata can use a custom on-disk ART; `redb-turbo` fork adds AES-256-GCM + zstd pages (28 B/page overhead).

## Durability Ladder (per write, not per database)

Pick the sync rung per write site (`references/durability-fsync.md` has full matrix):

- **fjall `PersistMode`**: `Buffer` (default, flush to the OS) → `SyncData` (`fdatasync`) → `SyncAll` (`fsync`, also used on journal rotation). With `manual_journal_persist(true)`, process-crash recovery is not guaranteed until the journal buffer is flushed. [fjall persist modes](https://docs.rs/fjall/latest/fjall/enum.PersistMode.html)
- **redb `Durability`**: `Immediate` (default, `pwrite` + `sync_data` on commit) vs `None` (**lost even on app crash** unless a later `Immediate` commit follows).
- **LMDB**: default flushes on commit; `NO_META_SYNC` = ACI-not-D; `NO_SYNC` = **corruption risk on system crash** (ACI-only if FS preserves write order and no `MDB_WRITEMAP`).
- **SQLite**: default `synchronous=FULL` (preserved under WAL: syncs WAL per commit). `WAL + synchronous=NORMAL` makes checkpoint the only I/O barrier (app-crash safe, recent commits may roll back on power loss).

**fsyncgate rule**: `fsync()` can return success after a failed writeback because the kernel discards failed pages and marks them clean. **Never retry `fsync()` and trust a later success.** fjall poisons the DB (`Error::Poisoned`); redb returns `PreviousIo`; restart and recover.

```rust
// fjall: per-batch durability vs manual persist
keyspace.insert(b"k", b"v")?;                  // PersistMode::Buffer (OS cache)
db.persist(fjall::PersistMode::SyncAll)?;       // fsync shared journal

// redb: per-transaction durability
let mut wtx = db.begin_write()?;
wtx.set_durability(redb::Durability::None)?;    // lost on app crash until next Immediate
wtx.commit()?;
```

## The `mmap` Decision

- **Read-mostly, working set in RAM**: LMDB's default **read-only mmap** keeps pages clean and reclaimable, avoiding dirty-page writeback stalls and TLB/dirty-tracking overhead (workload-dependent—verify working-set residency).
- **Write-heavy or larger-than-RAM**: avoid `mmap` writes (`MDB_WRITEMAP` often trails `pwrite` once working set exceeds RAM, drops wild-pointer protection, and forbids nested txns). Use `redb` (`pwrite` + `sync_data`) or an LSM (`fjall`), and benchmark both on your target medium.
- **LMDB at scale**: monitor free-list growth; schedule periodic compaction (`Env::copy_to_path` with `CompactionOption::Enabled`) or shard before `mdb_page_alloc` fragmentation stalls hit.

## LSM Quick Rules

- **Leveled point-read candidates**: probe up to all overlapping L0 tables and one table per non-overlapping lower level. Filters and caches affect actual I/O. Measure L0 depth, compaction backlog, and hit/miss tail latency together during sustained writes.
- **Fanout (`level_ratio_policy`)**: read-amp vs write-amp dial. Higher fanout = faster reads, higher write amp. `fjall` 3.1 defaults: 64 MiB tables, `l0_threshold = 4` (256 MiB L1), fanout `10`, 7 levels, 64 MiB memtable.
- **Bloom filters (`fjall` 3.1 defaults)**: `0.0001` FPR at L0, `10 bits/key` at L1+. Hash sharing (SHaMBa) keeps per-lookup hashing O(1). Only L0 filters and L0–L1 indexes stay pinned by default.
- **Compression (`fjall` 3.1 defaults)**: uncompressed L0–L1 data blocks and LZ4 from L2 down (index blocks uncompressed).
- **Block layout**: single-allocation blocks with embedded sparse indexes cut block memory overhead 2–5x for small keys/values and speed up uncached block reads.

## Pitfalls

- **LMDB format mismatch**: `heed` binds v1 (`0.9.x`); `heed3` binds v3 (`1.0.x`). Existing 0.9 DBs require dump/reload to open in 1.0.
- **LMDB `NOSYNC` + `MDB_WRITEMAP`**: `NOSYNC` risks DB corruption on OS crash; `MDB_WRITEMAP` drops wild-pointer protection and forbids nested transactions.
- **macOS `F_FULLFSYNC`**: Rust `sync_all`/`sync_data` and LMDB issue `F_FULLFSYNC` on macOS, while SQLite does not unless `PRAGMA fullfsync = ON`—do not compare sync-heavy macOS timings across engines without aligning barriers.
- **Crash verification**: derive the acknowledgment boundary from the promised failure model. For lossless machine-crash recovery, acknowledge only writes covered by a successful durability barrier. On sync failure, stop acknowledging and reconcile against recovered state. An independent client records acknowledged IDs and expected values. Check that all acknowledged IDs survive, no partially committed transaction is visible, and retrying an unacknowledged ID preserves the operation's semantics.
- **Two fault modes**: kill the writer before sync, after sync before acknowledgment, and after acknowledgment for process-crash coverage. For machine-crash claims, repeat on disposable storage using abrupt VM termination with controlled virtual-disk caching, or replay marked block-write prefixes onto fresh images with Linux `dm-log-writes`. Reopen each image and compare to the client ledger. Report the engine, filesystem, controller/cache and barrier configuration. A simulated fault validates that setup; hardware power-loss guarantees require evidence about the target hardware. [Linux block-write replay](https://docs.kernel.org/admin-guide/device-mapper/log-writes.html)

## Reference Files

| File | Read when |
|---|---|
| `references/durability-fsync.md` | Choosing per-write sync rungs, comparing engine flags, fsyncgate & macOS `F_FULLFSYNC` caveats |
| `references/lsm-tuning.md` | Tuning leveled LSM fanout, L0 depth, bloom filters, compression, or reading cross-engine numbers |
