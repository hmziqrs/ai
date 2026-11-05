# Bitmaps, rank/select — roaring mechanics, measured crossovers, crate choice

Labels are defined in the parent SKILL.md. **[local]** = space and behaviour,
rustc 1.99.1, 2026-11-05. **[local, timing]** = rustc 1.98.1, roaring 0.11.5,
2026-10-02, one session. **[author]** = paper- or crate-author-reported, not
independently reproduced. **[source]** = read in the crate source at the current
version.

## Roaring container mechanics [source, roaring 0.12.0]

Roaring splits the u32 universe into 65,536-value chunks; each chunk lives in
**exactly one** container, typed by its own density:

| Container | Layout | Wins when the chunk is… |
|---|---|---|
| **Array** | sorted `u16`, up to 4,096 values | sparse |
| **Bitmap** | `[u64; 1024]` = 8 KiB | dense |
| **Run** | intervals (RLE) | clustered (long runs) |

See `enum Store` in `src/bitmap/store/mod.rs` and `ARRAY_LIMIT` in
`src/bitmap/container.rs`. `RoaringTreemap` (the u64 version) is literally
`BTreeMap<u32, RoaringBitmap>` — high 32 bits index the map, each value is a
full low-bit roaring bitmap (`src/treemap/mod.rs`). Consequence: treemap
operations inherit BTreeMap's O(log n) top-level descent plus per-bucket
roaring costs; don't assume bitmap-constant behavior for scattered u64s.

**Run containers appear only when you ask.** Inserting 60,000 consecutive values
one at a time leaves one 8 KiB bitmap container (8,208 serialized bytes). Calling
`optimize()` turns it into a run container (15 bytes), and `insert_range` builds
one directly [local]. Call `optimize()` after bulk-loading clustered data, and use
`statistics()` to see which containers you actually have.

**Portable serialization:** `serialize_into` follows the
[Roaring format spec](https://github.com/RoaringBitmap/RoaringFormatSpec), and the
crate documents it as compatible with the official C/C++, Java and Go
implementations [source]. Bytes round-tripped between roaring-rs and CRoaring,
including run containers [local]; Java and Go were not run. If the id sets cross
language boundaries, that alone can decide for roaring, since plain
`HashSet`/`Vec` formats do not interoperate this way.

## What the paper claims [author, [arXiv:1402.6407](https://arxiv.org/abs/1402.6407)]

Java, 2014, before run containers existed.

- 4–5× faster intersections than Concise/WAH **on all tested densities**, on the
  synthetic benchmark.
- 50% of Concise's space, 25% of WAH's space on sparse bitmaps.
- Space and speed trade off by dataset, not uniformly. On Census2000 (average
  cardinality 30 over a 37M universe), roaring used **4× Concise's memory but was
  about 4× faster** at intersections, which is why the paper set that dataset aside.
- **Plain bitsets still win on dense data**, and are more than 10× slower on sparse
  bitmaps. On the two denser real datasets, CensusIncome and Weather, `BitSet` was
  1.6–2.4× faster for AND at 2.9–3.5× the memory. On the two sparser ones, Census1881
  and Wikileaks, roaring was faster and about 40× smaller.

## What was actually measured

Intersection cost, uniform-random sets [local, timing]. Ranges are two runs on roaring 0.12.0 and rustc 1.99.1, on an Apple M3 Max with other work
running, so read the ratios rather than the absolute times.

| case | roaring ∩ | sorted-vec ∩ | `HashSet` ∩, SipHash | `HashSet` ∩, foldhash |
|---|---|---|---|---|
| 100k in 2³² (0.002%) | 3.2–3.7 ms | 1.4–1.5 ms | 2.6–3.0 ms | **0.9–1.2 ms** |
| 1M in 2³² (0.023%) | 10.0–10.4 ms | 14.9–15.8 ms | 18.2–18.9 ms | **6.4–6.8 ms** |
| 100k in 2²⁴ (0.6%) | **0.14–0.16 ms** | 1.1–1.3 ms | 2.8–3.4 ms | 1.1 ms |
| 1M in 2²⁴ (5.8%) | **1.1–1.2 ms** | 14.8–14.9 ms | 22.4–23.7 ms | 8.3–9.3 ms |
| 6.36M in 2²⁴ (38%) | **0.18–0.21 ms** | 99–104 ms | 396–419 ms | 119–148 ms |

Contains (point lookup) [local, timing]:

- Below ~6% density: roaring **44–216 ns** vs `HashSet` **12–41 ns** with SipHash and
  **5–16 ns** with foldhash, so roaring is the wrong choice when lookups dominate a sparse set.
- 11%: roaring 14–20 ns, about level with SipHash (18–24 ns) and behind foldhash (9–15 ns).
  The change is the switch from array to bitmap containers at 4,096 values per chunk (6.25%).
- 21–38%: roaring 14–18 ns vs SipHash 50–79 ns and foldhash 29–41 ns. An older run
  measured parity at 38% (6.4 vs 6.5 ns, hasher not recorded), so treat this gap as
  sensitive to machine load.

Heap bytes on the same shapes, measured with a counting allocator [local]:

| case | sorted `Vec<u32>` | roaring heap | roaring serialized | `HashSet<u32>` |
|---|---|---|---|---|
| 100k in 2³² (0.002%) | 1× | 7.61× | 1.53× | 1.64× |
| 1M in 2³² (0.023%) | 1× | 1.36× | 0.63× | 2.62× |
| 1M in 2²⁴ (5.8%) | 1× | 0.54× | 0.50× | 2.70× |
| 6.36M in 2²⁴ (38%) | 1× | 0.08× | 0.08× | 1.65× |

**Decision rules that fall out:**

- Dense or clustered sets, or algebra-heavy workloads (∩/∪/difference chains)
  → **roaring**: 12–14× over sorted-vec at 5.8% density and about 500× at 38%.
- Small, sparse, point-lookup-dominated → **plain `Vec` (sorted) or
  `HashSet`**: at 100k in 2³², sorted-vec beats roaring on heap *and* merge speed
  (1.4–1.5 vs 3.2–3.7 ms). Roaring's sparse overhead is per-container, so it shows
  in memory far more than on disk.
- Intersections cross over at very low density: roaring passes sorted-vec between
  0.002% and 0.023%, and foldhash `HashSet` between 0.023% and 0.6%. An older run on an
  earlier roaring put this near 6% (6.81 vs 7.62 ms), so re-measure on your version.

**Caveat:** the timings are single-session, best-of-N, **uniform-random** data —
directional crossovers, not absolute rates. The clustered
[real-roaring-datasets](https://github.com/RoaringBitmap/real-roaring-datasets)
corpus was not measured; clustered data is where Run containers and the paper's
real-data numbers live, so verify the crossover on your own distribution before
committing.

## Rank/select crate choice: sucds vs vers-vecs vs sux

| Crate | Character | Claim to know |
|---|---|---|
| **sucds** 0.11.0 | curated; safe API, unsafe confined to a few internal parts | the Elias-Fano measurements in `ef-mphf-tries.md` used it; loads from a memory-mapped file in constant time per its README |
| **vers-vecs** 1.10.2 | Elias-Fano with predecessor/successor | constant time on average, logarithmic worst case [source]; BMI2 + popcnt on x86-64 worth **2–3× on rank/select** [author] |
| **sux** 0.15.4 | started from Vigna's Sux project, plus ports from the DSI Utilities | monotone MPHFs its README calls "the fastest available" [author] |

Choose sucds when you just need rank/select and Elias-Fano behind a safe API;
vers-vecs when you need predecessor/successor or are on x86 with BMI2 and
rank/select is hot; sux when chasing the fastest monotone MPHFs and willing to
take author-reported numbers on trust.

The classic bitvector constructions are available in sucds, with these bounds in
its docs [source]:

| Type | Rank | Select | Use |
|---|---|---|---|
| `Rank9Sel` | O(1) | O(lg u) | general default; Vigna's Rank9 with hinted select |
| `DArray` | O(1) | O(1) | select on dense sets; can carry more space overhead than `Rank9Sel` |
| `SArray` | O(lg u/n) | O(1) | very sparse sets; a wrapper over its Elias-Fano |

## War story: Bluesky's follow graph [author, [jazco.dev](https://jazco.dev/2024/04/20/roaring-bitmaps/)]

5.5M users / 164M follows stored as **per-user roaring bitmaps**:
~6.5 GB RAM / ~1.6 GB disk vs ~7.5 TB for naive dense bitmaps, with
intersections under 500 µs at over 70k req/s. The shape to steal: one roaring
bitmap per entity, feed/intersection queries as bitmap algebra at request
time. Numbers are author-reported, not reproduced, and the service is in Go.
