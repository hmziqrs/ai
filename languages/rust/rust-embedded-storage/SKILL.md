---
name: rust-embedded-storage
description: Durable local state in Rust — choose and tune an embedded storage engine. Use when the user says "fjall vs redb vs LMDB vs SQLite", "which embedded key-value store", "is sled production-ready", "pick a storage engine", "LSM or B-tree", "tune my LSM", "level fanout", "read/write amplification", "bloom filter bits per key", "mmap or pwrite", "MDB_WRITEMAP", "LMDB write stalls", "do I need fsync", "SyncAll vs SyncData", "durability vs throughput", "fsyncgate", or asks where to put durable queues, journals, or local on-disk state. Covers the engine chooser, the per-write durability ladder, the mmap decision, and LSM read/write-amp math. Does NOT fire on service architecture/runtime choice (rust-fast-architecture), rayon/pinning/caches (rust-parallel-cache), SIMD crates (rust-simd-crates), vector kernels (rust-simd-kernels), profiling/PGO triage (rust-superopt), in-RAM compact structures (rust-succinct-structures), string types/interning (rust-string-perf), or HTTP/gRPC/wire formats (rust-service-comms).
---

# Embedded Storage Engines — durable local state in Rust

Storage is the subsystem with its own correctness dimension: durability. Every
write buys crash-safety with a sync call and pays latency for it, and the
engine choice (B-tree vs LSM vs SQLite) sets the read/write amplification
profile before any tuning begins. This skill makes those three decisions in
order: engine, sync point, mmap.

Versions, defaults, and sync behaviour were checked against crate source on
2026-11-05: fjall 3.1.13 (lsm-tree 3.1.10), redb 4.4.0, heed 0.23.1, rusqlite
0.41.1 (bundled SQLite 3.54.1), LMDB 1.0.3.

## Scope and routing

This skill owns **durable local state**: engine choice (fjall / redb /
LMDB-via-heed / SQLite / sled), per-write durability semantics, the mmap
question, and LSM tuning.

Hand off instead of covering here:

| If the ask is… | Route to |
|---|---|
| Service-level architecture, single-writer vs MVCC, sharding, group-commit *pattern*, runtime choice | `rust-fast-architecture` |
| Rayon pools, thread pinning, NUMA, false sharing, caches, concurrent maps | `rust-parallel-cache` |
| Swap in a SIMD-accelerated crate | `rust-simd-crates` |
| Hand-writing or debugging vector kernels | `rust-simd-kernels` |
| "Make it faster" with no lever chosen; profiling; PGO/BOLT | `rust-superopt` |
| Succinct/compact in-RAM structures (roaring, Elias-Fano, MPHFs, ART-as-index) | `rust-succinct-structures` |
| String type selection, interning, Cow discipline | `rust-string-perf` |
| HTTP transport, gRPC/RPC stacks, wire formats | `rust-service-comms` |

Boundary with `rust-fast-architecture`: that skill decides *whether* and *how*
a service batches commits (group commit, write-behind); this skill decides
which sync call the commit path issues and what it actually guarantees.
Networked database servers are out of scope — this is embedded, in-process
storage.

## Provenance labels used throughout

- **[author]** — the engine's own author measured their own work. This is the
  default for perf numbers here (redb's cross-engine table, fjall's blog
  math); independent replication was generally not found.
- **[vendor]** — vendor-published, not reproduced.
- **[source]** — read in the crate or library source at the versions above.
- **[local]** — behaviour checks run on an Apple M3 Max with rustc 1.99.1: API
  compiles, default values, and crash recovery after `std::process::abort()`.
  Power loss was **not** tested.

No performance figure in this skill was measured locally. Treat every figure as
directional and re-bench on your hardware and working set.

## Step 0 — three decisions, in order

1. **Engine** (next section). B-tree vs LSM vs the SQLite baseline is the
   biggest lever and the hardest to reverse later.
2. **Sync point** (durability ladder, detail in `references/durability-fsync.md`).
   Pick it **per write, not per database** — this is where durability is
   bought and latency spent; a single database usually wants several rungs.
3. **mmap** (mmap decision). One-time, mostly settled by read/write ratio and
   whether the working set fits RAM.

## The engine chooser

| Engine | Shape | Use when | Watch out |
|---|---|---|---|
| **LMDB via heed** | mmap'd COW B+tree | Read-mostly, working set ~fits RAM. Fastest reads in redb's own comparison table: random reads 637 ms vs redb 1138 / rocksdb 2911 / fjall 2177 / sqlite 4283 [author] | A large, fragmented free list makes page allocation slow (ITS#10236, below). **Check which LMDB you get**: heed 0.23.1 binds the 0.9-format `mdb.master`, heed3 binds `mdb.master3`, which shares LMDB 1.0's newer format and adds encryption (`EncryptedEnv`) |
| **fjall 3.x** | Leveled LSM in Rust (`deny(unsafe_code)` with a few explicit exceptions; its lsm-tree dependency has `unsafe` blocks) | Write-heavy, data > RAM. Fastest batch writes (353 ms) and removals (6004 ms) in the same table [author] | LSM wants tuning — read/write-amp dial in `references/lsm-tuning.md`. A default write only reaches OS buffers |
| **redb 4.x** | COW B+tree, **no mmap** (pwrite + `sync_data`), two commit slots, MVCC single-writer | Pure-Rust typed KV where you want the sync path explicit. Fastest individual writes (920 ms) [author] | Reads sit between LMDB and the LSMs; largest files in the table (4.00 GiB uncompacted vs LMDB 2.61 GiB) |
| **SQLite (rusqlite)** | Battle-tested B-tree | Reliability trumps throughput — the baseline sled's README points to | Slowest random reads in the table (4283 ms) — the price of that record |
| **sled** | — | **Do not ship as your durability story.** Latest stable is 0.34.7 (2021); 1.0 is still alpha; its README says "sled is beta", sends reliability users to SQLite, storage price/performance to RocksDB, and multi-process workloads to LMDB, and flags a large in-progress rewrite | Its author's HYTRADBOI 2025 talk is titled "Throwing it all away - how extreme rewriting changed the way I build databases" |

How far to lean on that table: it is redb's author running every engine (Ryzen
9950X3D + Samsung 9100 PRO NVMe). Read the ordering row by row rather than as
"B-trees read, LSMs write": B-trees win random reads; LSMs win batch writes and
removals, plus compacted size for rocksdb; **B-trees also win individual synced
writes** (redb 920 ms, LMDB 1598 ms vs rocksdb 2432 ms, fjall 3488 ms). fjall's own
3.0 benchmarks are published as chart images, so no fjall-sourced numbers are quoted
here. https://github.com/cberner/redb#benchmarks ,
https://fjall-rs.github.io/post/fjall-3/ ,
https://github.com/spacejam/sled#known-issues-warnings

**LMDB 1.0** (2026-06-30, now 1.0.3) adds opt-in page encryption and checksums,
two-phase commit (`mdb_txn_prepare`), and incremental backup [source: `lmdb.h`]. Its
data format is version 3 where 0.9 is version 1 [source: `mdb.c`], so an existing 0.9
database needs a dump and reload; one wrapper's release notes say the same. heed
tracks its own branches rather than 1.0 releases: heed's `lmdb-master-sys` reports
0.9.70 and format 1, heed3's `lmdb-master3-sys` reports 0.9.90 and format 3. heed also
offers `nested_read_txn` for parallel reads inside an uncommitted write transaction.

Two niche facts:

- **FractalBits** keeps object-storage metadata in a custom on-disk adaptive radix tree
  keyed by full path, with atomic renames, and reports more than 1.3M 4-KB-object reads/s
  at p99 ~3 ms with a single r7g.4xlarge metadata node; the project calls itself beta
  [vendor, https://github.com/fractalbits-labs/fractalbits-main]. Metadata with
  path-shaped keys can beat a general engine.
- **redb-turbo** (fork) adds AES-256-GCM + zstd pages, reserving 28 B/page for encryption
  [author, https://github.com/russellromney/redb-turbo].

## The durability ladder (digest — detail in `references/durability-fsync.md`)

Per write, not per database:

- **fjall** `PersistMode`: default writes flush the journal to the OS (`Buffer`: survives
  an app crash, not power loss) → `SyncData` (fdatasync) → `SyncAll` (fsync; automatic on
  journal rotation). With `manual_journal_persist(true)` a write is **lost even on an app
  crash** until you call `persist` [local].
- **redb** `Durability::Immediate` (default) / `None`. A `None` commit is **lost even on an
  app crash** unless a later `Immediate` commit follows, which then makes it durable too
  [source + local].
- **LMDB**: default flush-on-commit; `NOMETASYNC` = ACI-not-D; `NOSYNC` = corruption risk on
  system crash (ACI-only if the FS preserves write order and no WRITEMAP).
- **SQLite**: default `synchronous=FULL`, and switching to WAL does not change it [local].
  WAL + `FULL` syncs the WAL on every commit. WAL + `NORMAL` makes "the checkpoint the only
  operation to issue an I/O barrier", so a commit can roll back after power loss, though the
  database stays consistent and survives an app crash.

And the fsync contract underneath all of them: **fsyncgate** (LWN 2018) — fsync() can return
success after a failed writeback because filesystems discard the failed pages and mark them
clean. **Do not retry fsync and trust the later success.** fjall poisons the database on a
failed persist and redb fails later operations with `PreviousIo`; both expect the process to
recover by restarting. Full semantics and what was not tested:
`references/durability-fsync.md`.
https://www.sqlite.org/wal.html , https://www.sqlite.org/pragma.html#pragma_synchronous ,
https://lwn.net/Articles/752063/

## The mmap decision

The debate, both sides on record:

- **Against** (CMU CIDR 2022, "Are You Sure You Want to Use MMAP…?"): four problems —
  transactional safety, I/O stalls, error handling (SIGBUS), and performance, including
  TLB-shootdown contention. MongoDB and InfluxDB abandonments are on record. Prescription:
  mmap only maybe, when the working set fits in memory and the workload is read-only, and
  otherwise never. https://db.cs.cmu.edu/mmap-cidr2022/
- **For** (Howard Chu's reply, 2024): LMDB's mmap is **read-only by default** — pages are
  always clean and instantly reclaimable, so the dirty-page critique doesn't apply. The
  paper's experiments use fio and never compare DBMS implementations. And on a shared machine
  only the OS can see global memory pressure.
  https://www.symas.com/post/are-you-sure-you-want-to-use-mmap-in-your-dbms
- **`MDB_WRITEMAP`** (lmdb.h): "may be slightly faster for DBs that fit entirely in RAM, but
  is slower for DBs larger than RAM." It also loses protection from wild pointer writes and
  cannot be used with nested transactions.
- **Field report**: ITS#10236, "fragmentation makes mdb_page_alloc slow": with a free list near
  a million entries, allocation went quadratic and reached 500 ms per allocated object in the
  reporter's workload of tens of GB. Open since 2024-07, targeted at LMDB 1.1.0.
  https://bugs.openldap.org/show_bug.cgi?id=10236 . Reports of multi-hundred-GB stalls and
  disk-growth pathologies fixed by sharding or compaction are forum anecdotes, unverified.

Decision: read-mostly with the working set in RAM → LMDB's default mmap is the argued-for case,
not the criticized one. Write-heavy or larger-than-RAM → stay off mmap'd writes: redb's pwrite +
`sync_data` design or an LSM, and if you are on LMDB at that scale, watch free-list growth and
plan periodic compaction (`Env::copy_to_path` with `CompactionOption::Enabled`) or sharding
before the stalls find you.

## LSM quick rules (digest — math in `references/lsm-tuning.md`)

- Worst-case point-read I/O = `L0_segments + (level_count − 1)` — so L0 depth is the term that
  shows up in read latency, and bloom filters are what keep the rest of the levels out of the
  I/O path.
- **Level fanout is the read-amp/write-amp dial**: high fanout = faster reads + higher write amp.
  fjall 3.1.13 defaults [source]: 64 MiB tables, L0 compaction at 4 tables, so a 256 MiB L1, and
  **fanout 10**; each level below is 10× the one above.
- Bloom filters: fjall defaults to a 0.0001 false-positive rate at L0 and **10 bits/key** below
  [source]. **Hash sharing** (SHaMBa) makes per-query hashing O(1) — otherwise checking more than
  24 segments can cost over 1 µs of CPU, "slower than simply reading from a SSD" [author, 2024].
- fjall v3: by default only L0 filter blocks and L0–L1 index blocks stay pinned in memory
  [source], and single-allocation blocks with embedded sparse indexes cut block memory overhead
  2–5× for small keys and values and make uncached block reads 2×–100× faster [author].
- fjall compresses per level: by default data blocks are uncompressed at L0–L1 and LZ4 from L2
  down, with index blocks uncompressed [source].

## War stories to quote when they apply

- **sled's long beta**: stable release from 2021, 1.0 still alpha, README deferring to other
  engines, storage rewrite (komora/marble). The lesson generalizes: a storage engine's correctness
  surface is enormous — prefer the engine with the reliability record unless you can absorb the
  risk.
- **LMDB allocation slowdown**: ITS#10236 above. Fragmentation of the free list under sustained
  writes is the recurring ingredient, and the reporter measured about an order of magnitude from
  their patch.

## Reference files

| File | Read when |
|---|---|
| `references/lsm-tuning.md` | Tuning a leveled LSM (fjall): the amplification math, the fanout dial, L0 discipline, bloom filter sizing and hash sharing, per-level compression, the full cross-engine comparison table with its caveats |
| `references/durability-fsync.md` | Choosing a sync point: what each rung survives, per-engine sync semantics (fjall PersistMode / redb Durability / LMDB flags / SQLite WAL), the fsyncgate contract, which layer owns the barrier, and what has not been crash-tested |
