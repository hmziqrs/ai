# LSM tuning — amplification, fanout, blooms, compression

Leveled-LSM tuning knobs for `fjall` 3.x (`lsm-tree` 3.1.10) and cross-engine baseline orderings.

## Amplification Math & Fanout

- **Candidate tables for leveled point reads**: at most `L0_segments + (level_count - 1)` when tables in each lower level do not overlap. An overlapping L0 table adds a possible probe. Bloom filters can rule it out and caches can serve blocks without disk access.
- **L0 discipline**: compare L0 depth and compaction backlog with point-read hit/miss p99 and write stalls during steady-state ingestion. Use the engine's per-level metrics or mark unavailable metrics and report indirect evidence.
- **Level sizing**: `L1 = target_size * l0_threshold`; `Ln = L1 * ratio^(n - 1)`.
- **Fanout dial**: higher fanout = faster reads, higher write amplification.
  - `fjall` 3.1 defaults: `Leveled`, 64 MiB tables, `l0_threshold = 4` (256 MiB L1), `level_ratio_policy = 10`, 7 levels, 64 MiB memtable.
  - Tune via `KeyspaceCreateOptions::compaction_strategy(Leveled::default().with_level_ratio_policy(vec![8.0]))` (lower for write-throughput-bound, higher for read-latency-sensitive).

## Bloom Filters & Block Layout

- **Defaults (`fjall` 3.1)**: `filter_policy` = `0.0001` FPR at L0, `10 bits/key` at L1+.
- **Hash sharing (SHaMBa)**: computes `key_hash` once per lookup (O(1) across segments); without it, checking >24 segments costs >1 us CPU.
- **Pinning (`KeyspaceCreateOptions`)**:
  - `filter_block_pinning_policy`: pins **L0 only** by default.
  - `index_block_pinning_policy`: pins **L0 and L1** by default.
- **Embedded sparse indexes**: single-allocation blocks cut block memory overhead 2–5x for small K/V and speed up uncached block reads 2–100x.
- Budget bloom bits/key before tuning fanout; if filter memory doesn't fit, the engine is mis-sized for the working set.

## Per-Level Compression

Configured via `KeyspaceCreateOptions` (`fjall` 3.1 defaults):
- `data_block_compression_policy`: with default `lz4` feature, L0–L1 are **uncompressed** and L2+ use **LZ4** (no compression if `lz4` feature is off).
- `index_block_compression_policy`: **uncompressed** at all levels by default.
- `redb` has no built-in compression (`redb-turbo` adds zstd pages).

## Cross-Engine Baseline (Directional Orderings)

From redb's single-machine comparison (Ryzen 9950X3D + Samsung 9100 PRO NVMe; lower is better, fastest in bold):

| Workload | LMDB | redb | rocksdb | fjall | sqlite |
|---|---|---|---|---|---|
| Random reads (ms) | **637** | 1138 | 2911 | 2177 | 4283 |
| Individual writes (ms) | 1598 | **920** | 2432 | 3488 | 7040 |
| Batch writes (ms) | 942 | 1595 | 451 | **353** | 2625 |
| Removals (ms) | 10435 | 23297 | 6900 | **6004** | 10323 |
| Bulk load (ms) | **9232** | 17063 | 13969 | 18619 | 15341 |
| Compacted size | 1.26 GiB | 1.69 GiB | **454.71 MiB** | 1000.95 MiB | 556.85 MiB |

Key takeaway: B-trees typically win random reads and **individual synced writes**; LSMs typically win **batch writes** and removals, depending on working set, key distribution, and sync mode. Re-benchmark finalists on your actual storage medium (NVMe vs network-attached).
- Note: `sled` (0.34.7) is omitted—its README defers reliability to SQLite, price/perf to RocksDB, and multi-process to LMDB.
