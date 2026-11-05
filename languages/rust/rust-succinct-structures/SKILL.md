---
name: rust-succinct-structures
description: Choosing compact and succinct data structures for Rust when memory footprint or set-algebra cost dominates. Fires on "roaring bitmap vs bitset vs HashSet", "rank/select", "Elias-Fano", "succinct data structure", "compress this set of ids", "intersection-heavy set algebra", "MPHF"/"perfect hash for frozen keys", "phf vs ph", "adaptive radix tree"/"ART", "Morton/Hilbert spatial keys", "fm-index"/"wavelet matrix", or millions of integer keys making RAM the bottleneck. Owns the density/mutability/query-axis decision — roaring vs sorted-Vec vs plain containers, Elias-Fano space tables, MPHF bits-per-key, ART, spatial keys. NOT for threading, concurrent maps, or hasher choice (rust-parallel-cache), SIMD crate picks (rust-simd-crates), vector kernels (rust-simd-kernels), profiling or type-size triage (rust-superopt), service architecture and runtimes (rust-fast-architecture), HTTP/gRPC/wire formats (rust-service-comms), string types/interning (rust-string-perf), or durable storage engines (rust-embedded-storage).
---

# Succinct & Compact Data Structures — roaring, Elias-Fano, MPHF, tries

Pick the right integer-key container when **memory footprint or set-algebra
cost** — not raw compute — is the constraint. Millions of ids at 19–79 B/key in
a `HashMap`, intersection chains over dense sets, a frozen key set probed
billions of times: each has a structure an order of magnitude smaller or
faster than the default, with measured crossovers to decide by.

## Scope and routing

This skill owns **in-memory compact/succinct structure selection**: roaring
bitmaps and rank/select, Elias-Fano, static/perfect hashing (MPHF), adaptive
radix tries, Morton/Hilbert spatial keys, fm-index.

Hand off instead of covering here:

| If the ask is… | Route to |
|---|---|
| "Make this faster" with no lever chosen; profiling triage; struct layout/type-size engineering | `rust-superopt` |
| Swap in an accelerated crate (SIMD hashing/JSON/…) | `rust-simd-crates` |
| Hand-writing or diagnosing SIMD kernels | `rust-simd-kernels` |
| Threading, concurrent maps, **mutable hasher/map choice** (SipHash/Fx/ahash tree), channels | `rust-parallel-cache` |
| Service architecture, runtime choice, serialization parse-vs-zero-copy | `rust-fast-architecture` |
| HTTP/gRPC transports and wire-format choice (prost vs serde, CBOR vs msgpack) | `rust-service-comms` |
| String type selection, interning, case/Cow discipline | `rust-string-perf` |
| Durable local state (fjall/redb/LMDB/SQLite), fsync semantics | `rust-embedded-storage` |

Key boundary: `rust-parallel-cache` owns the map you *mutate*; this skill
owns the structure you *froze*. Frozen key set → MPHF/Elias-Fano here;
runtime inserts → a real map there.

## Provenance labels used throughout

- **[local]** — measured on Apple M3 Max. Space, allocation and behaviour figures
  are from rustc 1.99.1 on 2026-11-05 with roaring 0.12.0, croaring 2.9.0, sucds
  0.11.0, vers-vecs 1.10.2, ph 0.11.0, phf 0.14.0, artmap 0.8.0, fm-index 0.3.1 and
  lindel 0.1.1. They do not vary between runs of the same seed.
- **[local, timing]** — single-thread release timings from rustc 1.98.1 with
  roaring 0.11.5 and sucds 0.9.1, 2026-10-02. Single-session, best-of-N,
  **uniform-random** data: treat every number as a directional crossover, never
  an absolute rate. The clustered real-roaring-datasets corpus was not measured —
  re-verify crossovers on your own distribution.
- **[author]** — paper- or crate-author-reported, not independently
  reproduced (the roaring paper, ph/sux/vers claims, Bluesky's numbers).
- **[source]** — read in the crate source or docs at the versions above.

## Step 0 — confirm the lever is memory or set algebra

Before swapping structures, check the bottleneck is what this skill fixes:

1. **Memory-bound?** RSS/live-heap ratio, set sizes × per-entry cost. A std
   `HashMap` at 1M keys costs 19 B/key for `<u32, u32>`, 36 for `<u64, u64>` and
   79 for `<String, u64>` with 10-byte keys [local]. If that dominates, the tables
   below apply.
2. **Set-algebra-bound?** Intersections/unions dominating, over integer
   sets → the roaring crossover table.
3. **Neither** — compute, IO, lock contention, or allocation rate → route
   out per the table above (`rust-superopt` for triage).

## The decision table — density × mutability × query axis

| Situation | Pick | Backing |
|---|---|---|
| Sparse integer set (<~6% of universe), point lookups dominate | sorted `Vec` or `HashSet` | below ~6%, `contains` costs 44–216 ns on roaring vs 5–16 ns on `HashSet` with foldhash [local, timing]; roaring takes 1.36× the heap of a sorted `Vec<u32>` at 0.023% density and 7.6× at 0.002% [local] |
| Intersections/unions, unless the set is extremely sparse; dense or clustered sets | **roaring** | 12–14× over a sorted-`Vec` merge at 5.8% (1.1–1.2 vs 14.8–14.9 ms); **about 500× at 38%** (0.18–0.21 vs 99–104 ms) [local, timing]; 0.54× and 0.08× the heap of a sorted `Vec<u32>` [local] |
| Dense set where speed matters more than memory | **plain bitset** | roaring paper: `BitSet` beats the compressed schemes on dense data. On its two denser real datasets `BitSet` was 1.6–2.4× faster for AND at ~3× the memory [author] |
| Frozen sorted integers, memory-bound | **Elias-Fano** (sucds) | 0.14–0.48× the bytes of sorted `Vec<u32>` [local]; rank ≈ binary search — the win is space, not speed [local, timing] |
| Frozen key set (any type), lookup-dominated, non-members impossible or checked | **MPHF + plain arrays** (`ph`) | 1.9–2.8 bits/key for the function [local], replacing the buckets and control bytes of a hash table. **Non-members get a wrong slot unless you store and compare keys** |
| Keys known at build time | **`phf`** (compile-time CHD) | zero runtime build, stores keys, returns `None` for non-members. Not 2–3 bits/key: 8 B of displacement per 3 keys, ~21 bits/key [source] |
| Predecessor/successor over a frozen sorted set | **vers-vecs** | constant time on average, logarithmic worst case [source]; BMI2+popcnt worth 2–3× on rank/select on x86-64 [author] |
| Ordered/range/prefix over dynamic keys | **ART** (`artmap`) | Node4/16/48/256 + path compression, O(k), almost 2× hash+RB-tree on TPC-C [author] |
| Spatial neighbors/range on points | **Morton/Hilbert key into u64** + any ordered structure | Hilbert needs about half the key ranges per square query: 16 vs 30 for 16×16 on a 256×256 grid [local]. Morton is the faster to compute [author] |
| Cross-language u32 id sets | **roaring** portable serialization | bytes round-trip between roaring-rs and CRoaring, run containers included [local]; compatible with the official C/C++, Java and Go implementations [source] |
| Compressed-text pattern search | **fm-index** (wavelet matrix over vers-vecs) | crate map below |

Mutability axis, in one line: **roaring / sorted Vec / HashSet / ART are
mutable; Elias-Fano, MPHF, phf, fm-index are build-once** — rebuild or batch
if the key set changes.

## Measured crossover — the numbers behind the table [local, timing]

Intersection cost, uniform-random sets, single-thread release. Ranges are two runs on roaring 0.12.0 and rustc 1.99.1, on an Apple M3 Max with other work
running, so read the ratios rather than the absolute times.

| case | roaring ∩ | sorted-vec ∩ | `HashSet` ∩, SipHash | `HashSet` ∩, foldhash |
|---|---|---|---|---|
| 100k in 2³² (0.002%) | 3.2–3.7 ms | 1.4–1.5 ms | 2.6–3.0 ms | **0.9–1.2 ms** |
| 1M in 2³² (0.023%) | 10.0–10.4 ms | 14.9–15.8 ms | 18.2–18.9 ms | **6.4–6.8 ms** |
| 100k in 2²⁴ (0.6%) | **0.14–0.16 ms** | 1.1–1.3 ms | 2.8–3.4 ms | 1.1 ms |
| 1M in 2²⁴ (5.8%) | **1.1–1.2 ms** | 14.8–14.9 ms | 22.4–23.7 ms | 8.3–9.3 ms |
| 6.36M in 2²⁴ (38%) | **0.18–0.21 ms** | 99–104 ms | 396–419 ms | 119–148 ms |

Read it as: for intersections, plain containers win only when the set is extremely
sparse. Roaring passes the sorted-`Vec` merge between 0.002% and 0.023%, and foldhash
`HashSet` between 0.023% and 0.6%. Point lookups are the opposite: array containers
become bitmaps at 4,096 values per chunk (6.25%), and below that roaring has the slowest
`contains` (44–216 ns vs 5–16 ns on foldhash `HashSet`). A point-lookup-dominated sparse
workload should not use roaring at all.

## Crate map

Versions are the latest on crates.io at 2026-11-05.

- **roaring** 0.12.0 (+ **croaring** 2.9.0 C bindings) — bitmaps, treemap,
  portable serialization.
- **sucds** 0.11.0 (safe public API, with unsafe confined to a few internals) /
  **vers-vecs** 1.10.2 (average constant-time pred/succ, BMI2 2–3×) / **sux** 0.15.4
  (Vigna; its README calls its monotone MPHFs the fastest available).
- **phf** 0.14.0 (compile-time; CHD by default, experimental `ptrhash` feature) /
  **ph** 0.11.0 (runtime MPHFs: FMPH 2.81, FMPHGO 2.21, PHast 1.93 bits/key at
  default settings on 1M `u64` keys [local]).
- **artmap** 0.8.0 (surrealdb's concurrent ART; its README badge says beta) /
  **art** 1.0.0 (its README still says pre-release).
- **fm-index** 0.3.1 — wavelet matrix over vers-vecs.
- **Layout pattern to copy:** regex-automata's dense DFA shrinks its alphabet into
  byte equivalence classes, then rounds each state's stride up to a power of two so
  state IDs convert with shifts instead of division. The alphabet tops out at 257
  symbols including EOI, so the stride tops out at 512 [source].

## Reference files

| File | Read when |
|---|---|
| `references/bitmaps-rank-select.md` | Choosing roaring vs plain containers (container mechanics, the full measured crossover + paper numbers, when plain bitsets still win), the sucds/vers-vecs/sux rank-select crate choice, or the Bluesky per-user-bitmap war story |
| `references/ef-mphf-tries.md` | Space-first static structures: the Elias-Fano measured space table and its space-not-speed verdict, MPHF/phf bits-per-key math (plus the wrong-output robustness caveat and a checked lookup), ART node layouts and artmap, Morton/Hilbert spatial keys |

## Sources

- Chambi, Lemire, Kaser, Godin, "Better bitmap performance with Roaring bitmaps": https://arxiv.org/abs/1402.6407
- Roaring format specification: https://github.com/RoaringBitmap/RoaringFormatSpec
- Leis, Kemper, Neumann, "The Adaptive Radix Tree" (ICDE 2013): https://db.in.tum.de/~leis/papers/ART.pdf
- Jaz, "An entire Social Network in 1.6GB (GraphD Part 2)": https://jazco.dev/2024/04/20/roaring-bitmaps/
- Voultapher, sort-research-rs robustness table: https://github.com/Voultapher/sort-research-rs/blob/main/writeup/unreasonable/text.md
- Crates: https://github.com/RoaringBitmap/roaring-rs, https://github.com/RoaringBitmap/croaring-rs, https://github.com/kampersanda/sucds, https://github.com/Cydhra/vers, https://github.com/vigna/sux-rs, https://github.com/rust-phf/rust-phf, https://github.com/beling/bsuccinct-rs, https://github.com/surrealdb/artmap, https://github.com/ajalab/fm-index, https://github.com/DoubleHyphen/lindel, https://github.com/DoubleHyphen/morton-encoding, https://github.com/rust-lang/regex/tree/master/regex-automata
