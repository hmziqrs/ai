# Durability and fsync semantics

Per-engine sync semantics and the underlying `fsync` contract.

## Survival Matrix

App-crash column tested via `std::process::abort()`; power-loss column is per engine docs/source (not hardware fault-tested).

| Rung | App crash | Power loss / OS crash |
|---|---|---|
| fjall default (`Buffer`) | survives | not guaranteed |
| fjall `manual_journal_persist(true)` before `persist` | **lost** | lost |
| fjall `SyncData` / `SyncAll` | survives | survives |
| redb `Durability::None` | **lost** | lost |
| redb `None` followed by `Immediate` commit | survives | survives after `Immediate` returns |
| redb `Durability::Immediate` (default) | survives | survives |
| LMDB default | survives | survives |
| LMDB `NO_SYNC` | survives | may lose txns or corrupt DB |
| SQLite WAL + `synchronous=NORMAL` | survives | consistent; recent commits may roll back |
| SQLite WAL + `synchronous=FULL` (default) | survives | survives |

## Per-Engine Sync APIs

Pick the rung **per write** (critical metadata -> top rung; bulk/reconstructible -> lower rung):

- **fjall (`PersistMode`)**:
  - `Buffer`: flush to OS (automatic unless `manual_journal_persist(true)`).
  - `SyncData`: `fdatasync` (use only if `fdatasync` is sufficient on your FS/OS).
  - `SyncAll`: `fsync` (automatic on journal rotation; `Drop` attempts it, crashes skip it).
  - Apply via `db.persist(mode)` (covers prior writes in shared journal) or `.durability(Some(mode))` on batch/transaction.
- **redb (`Durability`)**:
  - `Immediate` (default): `pwrite` + `sync_data` with two commit slots.
  - `None`: returns without sync; only durable once a subsequent `Immediate` commit succeeds.
  - `set_two_phase_commit(true)` (default off): adds a second `fsync` if xxhash checksum forgery is in threat model.
- **LMDB (`EnvFlags` via `heed`)**:
  - `NO_META_SYNC`: ACI-not-D (last txn may undo on OS crash).
  - `NO_SYNC`: corruption risk on OS crash unless FS preserves write order and `MDB_WRITEMAP` is off.
  - `MDB_WRITEMAP`: faster only when DB fits in RAM; slower above RAM, drops pointer protection, disables nested txns.
  - Apply via `EnvOpenOptions::flags` / `Env::set_flags`; flush on demand with `Env::force_sync`.
- **SQLite (`PRAGMA synchronous`)**:
  - Default is `FULL` (2), even after enabling `journal_mode=WAL`.
  - WAL + `FULL`: syncs WAL on every commit.
  - WAL + `NORMAL`: only checkpoints issue an I/O barrier.

## fsyncgate & Platform Caveats

1. **Never retry `fsync()` and trust a later success**: filesystems discard failed writeback pages and mark them clean, so a second `fsync()` returns `Ok`. On failure, treat the process as poisoned (`fjall` returns `Error::Poisoned`; `redb` returns `PreviousIo`) and restart to recover.
2. **Sync on the descriptor that wrote** (or one opened before the write); a newly opened FD may miss the writeback error.
3. **macOS `F_FULLFSYNC`**: Rust's `File::sync_all`/`sync_data` and LMDB issue `F_FULLFSYNC` on macOS; SQLite does **not** unless `PRAGMA fullfsync = ON` (default off). Do not compare sync-heavy macOS benchmarks directly against Linux or across engines with mismatched barrier strength.
