# Elias-Fano, MPHF, tries, spatial keys — space-first structures

Labels are defined in the parent SKILL.md. **[local]** = space and behaviour,
rustc 1.99.1, 2026-11-05. **[local, timing]** = rustc 1.98.1, sucds 0.9.1,
2026-10-02, one session. **[author]** = paper- or crate-author-reported, not
independently reproduced. **[source]** = read in the crate source.

Elias-Fano and perfect hashing trade **mutability for space**: build once from a
frozen key set, then query. If the set must change, roaring / sorted `Vec` /
`HashSet` (see `bitmaps-rank-select.md`) are the mutable side of the SKILL.md
decision table, and so is ART below.

## Elias-Fano — monotone integers at a fraction of sorted-Vec space

Measured bytes vs a sorted `Vec<u32>`, rank index included [local, sucds 0.11.0;
vers-vecs 1.10.2 for comparison]:

| set | sucds EF | vers-vecs EF |
|---|---|---|
| 100k keys in 2³² | **0.58×** | 0.54× |
| 1M keys in 2³² | **0.48×** | 0.44× |
| 1M keys in 2²⁴ | **0.23×** | 0.19× |
| 6.36M keys in 2²⁴ | **0.14×** | 0.11× |

Note the last row: at 38% density a roaring bitmap is smaller still (0.08×) and
stays mutable.

Query cost: up to 11% density, rank on sucds 0.11.0 costs 45–82 ns vs binary search over
the sorted Vec at 28–79 ns, and binary search falls behind only at 21–38% (108–279 ns vs
73–96 ns) [local, timing: rustc 1.99.1, M3 Max with other work running]. **The win is
space, not query speed** — at most densities queries land near binary search. Reach for Elias-Fano when the set is static,
sorted-int, and RAM/transfer-bound; skip it when you hoped for faster lookups.

Same caveat as the roaring table: uniform-random keys, single session —
directional, re-verify on your distribution.

## Perfect hashing — frozen key set + lookup-dominated

Two crates, split by when keys are known, and they differ in more than timing:

| | `ph` 0.11.0 (runtime) | `phf` 0.14.0 (compile-time) |
|---|---|---|
| Function size | FMPH 2.81, FMPHGO 2.21, PHast 1.93 bits/key [local, 1M `u64` keys, default settings] | 8 B of displacement per 3 keys, ~21 bits/key [source, CHD, λ = 3] |
| Stores keys | no | yes, with the values |
| Non-member lookup | **usually `Some(arbitrary slot)`**: FMPH 99,992 and FMPHGO 100,000 of 100,000 [local] | `None`: `get` compares the stored key [source, local] |
| Algorithm | fingerprinting (FMPH, FMPHGO), bucket placement (PHast) | CHD by default; experimental `ptrhash` feature |

The author figures are ~2.8, ~2.1 and "below 2" bits/key in the
[`ph` README](https://github.com/beling/bsuccinct-rs); FMPHGO came out a little
higher here.

The replacement math: a frozen key set with lookup-dominated access → MPHF + plain
array replaces a table's buckets, spare capacity and control bytes with about **2–3
bits/key** of function plus the payload. Std `HashMap` costs at 1M keys, measured
with a counting allocator [local]:

| Map | Heap per key |
|---|---|
| `HashMap<u32, u32>` | 18.9 B |
| `HashMap<u64, u64>` | 35.7 B |
| `HashMap<&str, u64>` (key bytes not counted) | 52.4 B |
| `HashMap<String, u64>` (10-byte keys, included) | 79.2 B |

That is the whole argument: hash maps pay for mutability (buckets, load factor,
control metadata) that a frozen set never uses. Keep the comparison honest, though:
a checked MPHF still stores the keys and the values.

Boundary with `rust-parallel-cache`: that skill owns the *mutable* hasher/
map choice (SipHash/Fx/ahash/foldhash tree). If keys can be inserted or
removed at runtime, you need a real map — route there. If the key set is
frozen after (or before) build, the MPHF here is the space win.

**Robustness caveat:** a frozen-key-set assumption is a *correctness* assumption,
not just a perf one. A bare MPHF maps every input to some slot, so a key outside the
set silently reads another key's value. The
[sort-research-rs robustness table](https://github.com/Voultapher/sort-research-rs/blob/main/writeup/unreasonable/text.md)
shows the same failure in hand-rolled code: with 5% of the data outside the assumed
values, its handwritten perfect-hash and branchless counters give silently incorrect
output, a `match` panics, and hash-map and B-tree versions only lose about 2×
efficiency. That "phf" is a one-line arithmetic hash, not the `phf` crate, whose
`get` returns `None`.

If any path can feed keys outside the frozen set, store the keys and compare,
which is what this does (compiled and run against 100,000 non-members [local]):

```rust
use ph::fmph;

struct FrozenMap {
    mphf: fmph::Function,
    keys: Box<[u64]>,
    vals: Box<[u32]>,
}

impl FrozenMap {
    fn new(pairs: &[(u64, u32)]) -> Self {
        let ks: Vec<u64> = pairs.iter().map(|p| p.0).collect();
        let mphf = fmph::Function::from(ks.as_slice());
        let mut keys = vec![0u64; pairs.len()].into_boxed_slice();
        let mut vals = vec![0u32; pairs.len()].into_boxed_slice();
        for &(k, v) in pairs {
            let i = mphf.get(&k).expect("every build key has a slot") as usize;
            keys[i] = k;
            vals[i] = v;
        }
        Self { mphf, keys, vals }
    }

    fn get(&self, k: u64) -> Option<u32> {
        let i = self.mphf.get(&k)? as usize;
        (*self.keys.get(i)? == k).then(|| self.vals[i])
    }
}

fn main() {
    let pairs: Vec<(u64, u32)> = (0..1000u64).map(|k| (k * 7 + 3, k as u32)).collect();
    let map = FrozenMap::new(&pairs);
    assert!(pairs.iter().all(|&(k, v)| map.get(k) == Some(v)));
    assert!((1u64 << 40..(1u64 << 40) + 100_000).all(|k| map.get(k).is_none()));
}
```

## ART — adaptive radix tree

Node layout ([ICDE 2013](https://db.in.tum.de/~leis/papers/ART.pdf) [author]):
**Node4 / Node16 / Node48 / Node256** fanout tiers (52, 160, 656 and 2,064 B) plus
**path compression** and lazy expansion, O(k) operations for key length k. Space is
bounded at 52 B/key in the worst case and often as low as 8.1 B/key. Inside HyPer
running TPC-C it was almost twice as fast as a hash + red-black tree combination and
almost four times a red-black tree alone. That is a mutable structure, with sorted
order that hash tables lack.

Rust state: crates are **young**. **`artmap`** 0.8.0 — surrealdb's concurrent ART
using optimistic lock coupling — has map, versioned, arena and set variants, and its
README badge says beta. `art` 1.0.0's README still calls itself pre-release. Use ART
when you need ordered/range/prefix queries over dynamic keys with better cache
behavior than a comparison tree; use `artmap` when that tree is shared across
threads, and run your own soak test before trusting a beta crate with production
data.

## Morton / Hilbert keys — any ordered structure becomes a spatial index

Interleave the coordinates of a point into a single u64 (Z-order / Morton
code) and *any* ordered structure — `BTreeMap`, sorted `Vec`, ART — becomes
a spatial index: neighbors in space cluster (mostly) as neighbors in key
order. Crates: **`morton-encoding`** 2.0.1 for Morton, **`lindel`** 0.1.1 for both
(last published 2021). Both ran here [local].

What decides a range query is how many separate key ranges it has to scan. Mean
ranges per random rectangle on a 256×256 grid, 2,000 trials [local, lindel]:

| Rectangle | Hilbert | Morton |
|---|---|---|
| 4×4 | 4.0 | 6.3 |
| 16×16 | 16.0 | 29.9 |
| 64×64 | 63.8 | 125.8 |
| 16×128 | 73.6 | 105.3 |

So prefer **Hilbert** when range scans dominate. lindel's own guidance is to choose
Morton when encoding speed matters more than locality [author].

This is the cheapest spatial-index move available: no new container, just a
key transformation on an ordered structure you already have.
