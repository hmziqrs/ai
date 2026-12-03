---
name: rust-succinct-structures
description: "Choose compact and succinct Rust data structures when memory or set algebra dominates: roaring bitmaps vs bitsets vs HashSet, rank/select, Elias-Fano, static MPHFs (ph/phf), adaptive radix trees (ART), Morton/Hilbert spatial keys, and fm-index."
---

# Succinct & Compact Data Structures

Pick the right integer-key or static container when **memory footprint or set-algebra cost** dominates.

## Routing

- Mutable hashers/maps (`foldhash`, `ahash`, `DashMap`), threading, caches -> `rust-parallel-cache`
- Profiling triage, general struct layout/padding -> `rust-superopt`
- SIMD crate swaps -> `rust-simd-crates` | Hand-written SIMD kernels -> `rust-simd-kernels`
- String types/interning -> `rust-string-perf` | Durable local storage -> `rust-embedded-storage`
- Service architecture/zero-copy embedded formats -> `rust-fast-architecture` | Wire formats -> `rust-service-comms`

Boundary: `rust-parallel-cache` owns maps you *mutate*; this skill owns structures you *freeze* or compress (roaring/sorted `Vec`/ART are mutable; Elias-Fano, MPHF, `phf`, `fm-index` are build-once).

## Step 0: Confirm the Lever

1. **Memory-bound?** Std `HashMap` at 1M keys costs ~19 B/key (`<u32, u32>`), ~36 B (`<u64, u64>`), ~79 B (`<String, u64>` with 10-B keys).
2. **Set-algebra-bound?** Intersections/unions over integer sets -> roaring crossover table below.
3. **Neither** -> route to `rust-superopt` for triage.

```rust
// Checked runtime MPHF: store keys alongside values so non-members return None
let i = self.mphf.get(&k)? as usize;
(*self.keys.get(i)? == k).then(|| self.vals[i])

// Roaring bulk load: convert bitmaps to RLE run containers
bm.insert_range(1_000..50_000);
bm.optimize();
```

## Decision Table (Density x Mutability x Query Axis)

| Situation | Pick | Key metric / caveat |
|---|---|---|
| Sparse integer set (<~6% density), point lookups dominate | sorted `Vec<u32>` or `HashSet` (`foldhash`) | Below ~6%, roaring `contains` is 44–216 ns vs 5–16 ns on `foldhash` `HashSet`; roaring takes 1.36x–7.6x heap of sorted `Vec` |
| Intersections/unions (except ultra-sparse) or clustered/dense sets | **roaring** (`roaring` / `croaring`) | 12–14x faster than sorted-`Vec` merge at 5.8%, ~500x at 38%; 0.54x and 0.08x heap of sorted `Vec<u32>` |
| Dense set where raw AND speed beats memory | **plain `BitSet`** | 1.6–2.4x faster AND on dense real datasets at ~3x memory |
| Frozen sorted integers, memory-bound | **Elias-Fano** (`sucds`) | 0.14–0.48x bytes of sorted `Vec<u32>`; query speed ~ binary search (win is space, not speed) |
| Frozen key set (runtime), lookup-dominated | **MPHF + plain arrays** (`ph`) | 1.9–2.8 bits/key for function; **must store & compare keys if non-members are possible** |
| Frozen key set known at compile time | **`phf`** (CHD / `ptrhash`) | Zero runtime build, stores keys, returns `None` for non-members (~21 bits/key) |
| Predecessor/successor on frozen sorted set | **`vers-vecs`** | O(1) avg / O(log n) worst; BMI2+popcnt gives 2–3x on x86-64 rank/select |
| Ordered/range/prefix queries on dynamic keys | **ART** (`artmap`) | Node4/16/48/256 + path compression, O(k); `artmap` is beta concurrent ART |
| Spatial neighbor/range queries | **Hilbert/Morton `u64` key** (`lindel` / `morton-encoding`) | Hilbert needs ~half as many key ranges per square query as Morton; Morton encodes faster |
| Cross-language `u32` id sets | **roaring** portable serialization | Round-trips between `roaring-rs`, `croaring`, C/C++, Java, Go |
| Compressed-text pattern search | **`fm-index`** | Wavelet matrix over `vers-vecs` |

## Roaring vs Plain Containers Crossover (Uniform-Random `u32`)

| Case (density) | roaring `∩` | sorted-`Vec` `∩` | `HashSet` `∩` (`SipHash`) | `HashSet` `∩` (`foldhash`) |
|---|---|---|---|---|
| 100k in 2^32 (0.002%) | 3.2–3.7 ms | 1.4–1.5 ms | 2.6–3.0 ms | **0.9–1.2 ms** |
| 1M in 2^32 (0.023%) | 10.0–10.4 ms | 14.9–15.8 ms | 18.2–18.9 ms | **6.4–6.8 ms** |
| 100k in 2^24 (0.6%) | **0.14–0.16 ms** | 1.1–1.3 ms | 2.8–3.4 ms | 1.1 ms |
| 1M in 2^24 (5.8%) | **1.1–1.2 ms** | 14.8–14.9 ms | 22.4–23.7 ms | 8.3–9.3 ms |
| 6.36M in 2^24 (38%) | **0.18–0.21 ms** | 99–104 ms | 396–419 ms | 119–148 ms |

In these uniform-random samples, Roaring passes sorted-`Vec` merge between 0.002% and 0.023%, and `foldhash` `HashSet` between 0.023% and 0.6%. The 4,096-value threshold per 65,536-value chunk describes a container representation change. Measure point-lookup crossover separately using your actual hit/miss mix, clustering, and compressed runs.

## Crate Map & Layout Pattern

- **Bitmaps**: `roaring`, `croaring` (C bindings). Call `RoaringBitmap::optimize()` (not `run_optimize()`, which does not exist in `roaring`) after bulk-inserting clustered runs (converts 8 KiB bitmaps into RLE run containers), or use `insert_range()`.
- **Rank/select & Elias-Fano**: `sucds` (safe API: `Rank9Sel`, `DArray`, `SArray`), `vers-vecs` (pred/succ, x86 BMI2), `sux` (monotone MPHFs).
- **MPHFs**: `ph` (runtime: `FMPH` 2.81, `FMPHGO` 2.21, `PHast` 1.93 bits/key), `phf` (compile-time CHD / `ptrhash`, stores keys & checks non-members).
- **On-disk indexes**: use a documented portable format where available, such as Roaring's format for 32-bit sets. For custom MPHF artifacts, version the format and store hash parameters and checked section offsets/lengths. Validate compatibility, integrity and array bounds before use or memory mapping. Test old format, corrupt/truncated input, reopen, and non-member keys. Keep a rebuild or migration path across algorithm changes.
- **Benchmark selection**: run candidates on identical seeded key sets and the same recorded lookup sequence. Include sparse and dense containers, random and clustered IDs, and the production negative-query ratio. When unavailable, include hit-only, mixed, and miss-heavy arms and label them synthetic. Measure hit and miss latency separately, set algebra when required, serialized size and loaded resident memory. Include the key or fingerprint storage needed to validate MPHF results. Compare exact answers with a reference set and reopen the saved index before timing its loaded representation.
- **Tries / Spatial / Text**: `artmap` (concurrent ART, beta), `art` (pre-release), `lindel` (Hilbert+Morton), `morton-encoding`, `fm-index`.
- **DFA layout pattern (`regex-automata`)**: shrink alphabet into byte equivalence classes and round state stride to a power of two (max 512) so state IDs index via bit-shifts instead of division.

## Pitfalls

- **Bare MPHF non-member aliasing**: `ph::fmph::Function::get(&unknown)` returns `Some(arbitrary_slot)` for non-members. Always store keys and compare on lookup if unknown keys can arrive.
- **Roaring on sparse point-lookups**: below ~6.25% chunk density (4,096 items/chunk), roaring uses array containers and `contains` is 44–216 ns vs 5–16 ns for `foldhash` `HashSet`.
- **`RoaringTreemap` (`u64`)**: backed by `BTreeMap<u32, RoaringBitmap>`, so scattered `u64` keys pay `O(log n)` tree descent per chunk.
- **Elias-Fano expectations**: space drops to 0.14–0.48x of sorted `Vec<u32>`, but query latency tracks binary search—do not pick it for lookup speed.
- **Clustered vs uniform data**: run containers only activate via `insert_range()` or `optimize()`—verify density crossovers on your actual key distribution.
- **Spatial curve choice**: use `lindel::hilbert_encode` for range-scan queries (~half as many ranges as Z-order); use Morton when encode speed dominates.

## Reference Files

| File | Read when |
|---|---|
| `references/bitmaps-rank-select.md` | Roaring container internals (`optimize()`, `RoaringTreemap`), heap ratios, `sucds` vs `vers-vecs` vs `sux` |
| `references/ef-mphf-tries.md` | Elias-Fano space/speed table, `ph` vs `phf` bits/key + checked MPHF pattern, ART, Morton vs Hilbert range counts |
