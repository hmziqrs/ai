# LSM tuning — amplification math, fanout, blooms, L0

Leveled-LSM mechanics for fjall 3.x. Provenance: the LSM math is **[author]** (fjall's blog);
defaults are **[source]**, read in fjall 3.1.13 and lsm-tree 3.1.10; the option names were compiled
against fjall 3.1.13 **[local]**; the cross-engine table is **[author]**, run by redb's author (Ryzen
9950X3D + Samsung 9100 PRO NVMe). No performance figure here was measured locally. Sources:
https://fjall-rs.github.io/post/lsm-leveling/ ,
https://fjall-rs.github.io/post/bloom-filter-hash-sharing/ ,
https://fjall-rs.github.io/post/fjall-3/ ,
https://github.com/cberner/redb#benchmarks

## The amplification math

- **Worst-case point-read I/O = `L0_segments + (level_count − 1)`.** Every L0 segment is an
  independent place a key can live, and each level below contributes one more possible probe.
- **L0 discipline** (a direct consequence of that formula): L0 depth is the read-latency term you
  actually control. Each extra L0 segment adds one I/O to the worst-case point read *before* blooms
  even get consulted — keep L0 shallow by flushing/compacting it into leveled data promptly rather
  than letting many unmerged segments accumulate.
- **Level fanout is the read-amp/write-amp dial.** High fanout = faster reads + higher write amp. L1
  is `target_size × l0_threshold`, and each Ln below is `L1 × ratio^(n−1)` [source].
- **fjall 3.1.13 defaults** [source]: `Leveled` with 64 MiB tables, `l0_threshold` 4 (so a 256 MiB L1),
  and `level_ratio_policy` of **10**, over 7 levels, with a 64 MiB memtable. The 2024 leveling post
  illustrates with a fanout of 8; do not take that as the default. Move fanout when the workload is
  read-latency-sensitive (up) or write-throughput-bound (down) with
  `Leveled::default().with_level_ratio_policy(vec![8.0])`, passed to
  `KeyspaceCreateOptions::compaction_strategy`, and re-measure — no crossover numbers for this dial
  were independently reproduced.

## Bloom filters

- fjall's default `filter_policy` [source]: a 0.0001 false-positive rate at L0 and **10 bits/key** at
  L1 and below.
- **Hash sharing (SHaMBa) makes per-query hashing O(1)**: compute the key's hash once and reuse it for
  every filter checked. Without it, re-hashing per segment is what makes deep L0/low levels expensive:
  **checking more than 24 segments can cost more than 1 µs of CPU**, which "may become slower than simply
  reading from a SSD" [author, 2024 post, which fjall's site now marks as outdated]. lsm-tree 3.1.10
  still computes one `key_hash` per lookup [source].
- **fjall v3 pinning**: bloom filters no longer have to stay in memory. The 3.0 post says L0 and L1
  filters stay pinned by default; in 3.1.13 the default is `filter_block_pinning_policy` pinning **L0
  only**, and `index_block_pinning_policy` pinning L0 and L1 [source]. Change them with the same-named
  `KeyspaceCreateOptions` methods.
- **Single-allocation blocks with embedded sparse indexes** cut block memory overhead **2–5×** for
  smallish keys and values, and make uncached block reads **2×–100×** faster, depending on block size and
  item count [author].

Practical read: blooms are the reason the `L0 + (levels − 1)` worst case rarely arrives — budget their
bits per key first, then tune fanout. If you cannot afford the filter memory, the engine is mis-sized for
the working set.

## Per-level compression

fjall configures compression per level with `data_block_compression_policy` and
`index_block_compression_policy`. Defaults [source]: with the `lz4` feature, which is on by default, data
blocks are uncompressed at L0 and L1 and LZ4 from L2 down; without it, data blocks are uncompressed. Index
blocks are uncompressed either way. No per-level ratio or throughput numbers were found for these engines,
so benchmark on your data before changing the policy. redb has no compression; its fork redb-turbo adds zstd
pages, a B-tree page format rather than LSM levels.

## The cross-engine comparison table [author]

redb's own comparison, one machine (Ryzen 9950X3D + Samsung 9100 PRO NVMe), lower = better, fastest in bold:

| Workload | LMDB | redb | rocksdb | fjall | sqlite |
|---|---|---|---|---|---|
| Random reads (ms, first pass) | **637** | 1138 | 2911 | 2177 | 4283 |
| Individual writes (ms) | 1598 | **920** | 2432 | 3488 | 7040 |
| Batch writes (ms) | 942 | 1595 | 451 | **353** | 2625 |
| Removals (ms) | 10435 | 23297 | 6900 | **6004** | 10323 |
| Bulk load (ms) | **9232** | 17063 | 13969 | 18619 | 15341 |
| Compacted size | 1.26 GiB | 1.69 GiB | **454.71 MiB** | 1000.95 MiB | 556.85 MiB |

How much to trust it:

- It is **redb's author running every engine including their own**, so lean on orderings, not on the gaps.
- Read it row by row. B-trees win random reads and individual synced writes; LSMs win batch writes and
  removals. "LSMs write faster" holds only for batched writes here.
- **fjall publishes its 3.0 benchmarks as chart images**, so there are no fjall-sourced numbers in text form
  to compare against.
- Absolute ms values are one machine's shape; the orderings are the durable content. Re-bench the finalists on
  your storage medium (NVMe vs SSD vs network-attached changes the I/O-stall picture, see the mmap field report
  in SKILL.md).
