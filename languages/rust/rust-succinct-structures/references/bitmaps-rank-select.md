# Bitmaps, rank/select — roaring mechanics & crate choice

## Roaring Container Mechanics (`roaring`)

Roaring partitions the `u32` universe into 65,536-value chunks; each chunk uses one container type:

| Container | Layout | Wins when chunk is |
|---|---|---|
| **Array** | sorted `u16` (up to 4,096 values) | sparse (<6.25%) |
| **Bitmap** | `[u64; 1024]` (8 KiB) | dense |
| **Run** | intervals (RLE) | clustered (long runs) |

- **`RoaringTreemap` (`u64`)**: `BTreeMap<u32, RoaringBitmap>` keyed by high 32 bits—inherits `BTreeMap` `O(log n)` descent plus per-bucket roaring cost.
- **Run containers require opt-in**: sequential `insert()` leaves an 8 KiB bitmap (8,208 B serialized); call `optimize()` after bulk-loading clustered data (shrinks 60k consecutive values to 15 B) or use `insert_range()`. Inspect with `statistics()`.
- **Portable serialization**: `serialize_into` follows the official Roaring format spec and round-trips between `roaring-rs`, `croaring`, C/C++, Java, and Go.

## Heap & Lookup Ratios vs Plain Containers

| Case | sorted `Vec<u32>` | roaring heap | roaring serialized | `HashSet<u32>` |
|---|---|---|---|---|
| 100k in 2^32 (0.002%) | 1x | 7.61x | 1.53x | 1.64x |
| 1M in 2^32 (0.023%) | 1x | 1.36x | 0.63x | 2.62x |
| 1M in 2^24 (5.8%) | 1x | 0.54x | 0.50x | 2.70x |
| 6.36M in 2^24 (38%) | 1x | 0.08x | 0.08x | 1.65x |

- **Point lookup (`contains`)**:
  - `<6%`: roaring 44–216 ns vs `HashSet` 12–41 ns (`SipHash`) / 5–16 ns (`foldhash`) -> avoid roaring for sparse point-lookup-heavy sets.
  - `11%`: roaring 14–20 ns (array->bitmap switch at 4,096 values/chunk).
  - `21–38%`: roaring 14–18 ns vs `SipHash` 50–79 ns / `foldhash` 29–41 ns.
- **Plain `BitSet`**: beats roaring by 1.6–2.4x on AND for dense real datasets at ~3x memory; >10x slower on sparse sets.
- Verify crossovers on clustered data (not just uniform-random).

## Rank/Select Crates: `sucds` vs `vers-vecs` vs `sux`

| Crate | Pick when | Key traits |
|---|---|---|
| **`sucds`** | Default safe rank/select & Elias-Fano | Safe public API; supports constant-time mmap loading |
| **`vers-vecs`** | Predecessor/successor or hot x86-64 rank/select | `O(1)` avg / `O(log n)` worst pred/succ; BMI2 + popcnt 2–3x speedup |
| **`sux`** | Monotone MPHFs | Vigna's Sux / DSI ports |

`sucds` bitvector constructions:
- `Rank9Sel`: Rank `O(1)`, Select `O(lg u)` — general default (Vigna's Rank9 + hinted select).
- `DArray`: Rank `O(1)`, Select `O(1)` — dense sets (higher space overhead than `Rank9Sel`).
- `SArray`: Rank `O(lg u/n)`, Select `O(1)` — very sparse sets (Elias-Fano wrapper).

Tip: for entity-relationship graphs (e.g., per-user follow/tag sets), store one `RoaringBitmap` per entity and evaluate feed/filter queries as bitmap `AND`/`OR`/`ANDNOT` at request time.
