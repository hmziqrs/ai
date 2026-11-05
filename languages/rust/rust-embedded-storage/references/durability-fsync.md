# Durability and fsync semantics

Per-engine sync semantics and the fsync contract underneath them. Versions: fjall
3.1.13, redb 4.4.0, heed 0.23.1, rusqlite 0.41.1 (SQLite 3.54.1), LMDB `lmdb.h` from
`lmdb-master-sys` 0.2.6. Sources: https://www.sqlite.org/wal.html ,
https://www.sqlite.org/pragma.html#pragma_synchronous ,
https://lwn.net/Articles/752063/ .

## What each rung survives

The app-crash column was run: write, commit, `std::process::abort()`, reopen, read
[local: Apple M3 Max, rustc 1.99.1]. The power-loss column comes from each engine's docs and
source and was **not** tested.

| Rung | App crash | Power loss or OS crash |
|---|---|---|
| fjall default write (`Buffer`) | survives | not guaranteed |
| fjall `manual_journal_persist(true)`, before `persist` | **lost** | lost |
| fjall `SyncData` / `SyncAll` | survives | survives |
| redb `Durability::None` | **lost** | lost |
| redb `None`, then a later `Immediate` commit | survives | survives once that commit returns |
| redb `Durability::Immediate` (default) | survives | survives |
| LMDB default | survives | survives |
| LMDB `NO_SYNC` | survives | may lose recent transactions or corrupt the database |
| SQLite WAL + `synchronous=NORMAL` | survives | consistent, but recent commits may roll back |
| SQLite WAL + `synchronous=FULL` (default level) | survives | survives |

The two **lost** rows are the trap: these are not "skip the fsync" modes. The data is still in
the process, so restarting after a panic-abort or OOM kill can drop it.

## The ladder — pick the rung **per write, not per database**

One database usually wants several rungs: the metadata write that must survive power loss, the
bulk load that must only survive the process, the hot counter that can be reconstructed. Choosing
one flag for the whole database pays the top rung's latency on every write or risks the bottom
rung's loss on the write that mattered.

### fjall — `PersistMode`

| Rung | Call | Survives |
|---|---|---|
| `Buffer` | flush to OS; automatic per write unless `manual_journal_persist(true)` | app crash, **not power loss** |
| `SyncData` | fdatasync | power loss (data); fjall's doc says to use it only if you know `fdatasync` is sufficient for your file system and OS |
| `SyncAll` | fsync | power loss (data + metadata) — **automatic on journal rotation** |

Two ways to apply a rung [source + local]: `db.persist(mode)` covers all earlier writes in the
shared journal, and `db.batch().durability(Some(mode))` or a transaction's `.durability(...)`
applies it at that commit. Dropping the database also tries `SyncAll`, but a crash skips that.

### redb — `Durability`

- `Immediate` (default) — persistent by the time `WriteTransaction::commit` returns. redb's
  no-mmap design puts the write path on `pwrite` + `sync_data`, with two commit slots, so the
  sync point is explicit in the API rather than a flag on the environment.
- `None` — commit returns without a sync, and in redb's words the commit will "not be persisted
  to disk unless followed by a commit with `Durability::Immediate`". Use it only for
  reconstructible writes, and finish a batch with one `Immediate` commit.
- `set_two_phase_commit(true)` (default off) adds a second fsync. Crash recovery normally picks
  the newer commit slot with a valid xxhash checksum, and the doc raises 2-phase commit as the
  alternative if a crafted workload could forge that checksum.

### LMDB — environment flags (lmdb.h)

- Default: flush-on-commit.
- `NOMETASYNC` = **ACI-not-D** — integrity holds, but a system crash may undo the last committed
  transaction.
- `NOSYNC` = **corruption risk on system crash** — ACI-only if the filesystem preserves write
  order and no `WRITEMAP` is set. This is the sharp edge: not "slightly less durable," corruptible.
- `MDB_WRITEMAP` (lmdb.h, verbatim): "may be slightly faster for DBs that fit entirely in RAM, but
  is slower for DBs larger than RAM." It also gives up protection from wild pointer writes.

`mdb_env_set_flags` may change `NOSYNC`/`NOMETASYNC` at any time, and the C `mdb_txn_begin` takes
them per transaction [source]. heed exposes them as `EnvFlags::{NO_SYNC, NO_META_SYNC}` through the
unsafe `EnvOpenOptions::flags` and `Env::set_flags`; `Env::force_sync` flushes on demand [local].

### SQLite WAL — `synchronous`

- Default is `FULL`, and turning on WAL does not change it: a fresh bundled rusqlite database reads
  `journal_mode=delete, synchronous=2`, then `wal, 2` [local].
- `synchronous=FULL` in WAL mode syncs the WAL on every commit and is fully durable.
- `synchronous=NORMAL` in WAL mode makes **"the checkpoint the only operation to issue an I/O
  barrier"** (sqlite.org/wal.html). The docs say WAL mode then "does lose durability": a committed
  transaction "might roll back following a power loss or system crash", though the database stays
  consistent, and transactions are durable across application crashes in every mode.

Ladder summary: the rungs differ per engine but the question is identical — *which syscall, on which
write* — and the answer belongs at the call site.

## fsyncgate — the contract under every rung

**fsync() can return success after a failed writeback**: when a buffered write fails, filesystems
usually discard the data and mark the pages clean, so a later fsync has nothing left to report. A
file opened after the error may also never see it (LWN 2018, "PostgreSQL's fsync() surprise" —
https://lwn.net/Articles/752063/). Three rules follow:

1. **Never retry fsync and trust the later success.** The first failure means the data may be gone.
   Treat it as fatal for that process: stop, restart, and recover from the last state known durable.
   The engines here agree [source]: fjall poisons the database after a failed persist
   (`Error::Poisoned`, whose doc says to let the application crash and recover, citing
   https://www.usenix.org/system/files/atc20-rebello.pdf), and redb records the failure and returns
   `PreviousIo` from later operations.
2. **Sync on the descriptor that wrote**, or at least one opened before the write. LWN's PostgreSQL
   case lost errors because a separate process opened the file afterwards.
3. **Know which layer owns the barrier.** Engine flag, WAL checkpoint, your own `File::sync_all` —
   when the process crashes, exactly one of them is on the hook. If you cannot name it, you do not
   have a durability guarantee, you have a hope.

**macOS laptops differ** [source + local]: Rust's `File::sync_all` and `sync_data` issue
`F_FULLFSYNC` there, and so does LMDB, but SQLite does not unless `PRAGMA fullfsync` is on (it defaults
to off). Sync-heavy benchmarks on a Mac therefore compare different guarantees, and Linux numbers will
not match them.

## Crash-testing — not covered

This skill has no fault-injection recipe. The checks above use process abort only; they do not simulate
power loss, torn writes, or lying disks, so they cannot confirm the power-loss column. Deterministic
simulation testing of services (TigerBeetle-style, owned by `rust-fast-architecture`) is a different
technique from storage-engine crash-consistency testing. Validate durability claims against each engine's
documented guarantees and treat any crash-consistency assertion you have not tested as unverified.

## Related war story

sled's "known issues, warnings" section is the standing example of an engine being explicit about not being
done (README says "sled is beta" and defers to SQLite/RocksDB/LMDB; storage rewrite under komora/marble):
https://github.com/spacejam/sled#known-issues-warnings
