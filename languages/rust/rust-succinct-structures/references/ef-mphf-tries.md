# Elias-Fano, MPHF, tries, spatial keys

Static/space-first structures (Elias-Fano, `ph`, `phf`) trade mutability for space; ART and spatial keys on ordered containers stay mutable.

## Elias-Fano (Frozen Sorted Integers)

Bytes vs sorted `Vec<u32>` (including rank index):

| Set | `sucds` EF | `vers-vecs` EF |
|---|---|---|
| 100k keys in 2^32 | 0.58x | 0.54x |
| 1M keys in 2^32 | 0.48x | 0.44x |
| 1M keys in 2^24 | 0.23x | 0.19x |
| 6.36M keys in 2^24 | 0.14x | 0.11x |

- At 38% density, roaring is smaller (0.08x) and mutable.
- **Win is space, not speed**: up to 11% density, `sucds` rank (45–82 ns) tracks binary search (28–79 ns); binary search only trails at 21–38% (108–279 ns vs 73–96 ns).

## Minimal Perfect Hashing (`ph` vs `phf`)

| Property | `ph` (runtime) | `phf` (compile-time) |
|---|---|---|
| Function size | FMPH 2.81, FMPHGO 2.21, PHast 1.93 bits/key | ~21 bits/key (CHD, 8 B per 3 keys; `ptrhash` experimental) |
| Stores keys | No | Yes (with values) |
| Non-member lookup | **Returns `Some(arbitrary slot)`** | Returns `None` (compares stored key) |

Std `HashMap` heap per key at 1M keys: `<u32, u32>` 18.9 B, `<u64, u64>` 35.7 B, `<&str, u64>` 52.4 B (excl. key bytes), `<String, u64>` (10-B keys) 79.2 B.

**Robustness trap**: a bare MPHF silently aliases non-members to another key's slot. If non-members can ever be queried, store keys alongside values and verify equality:

```rust
struct FrozenMap { mphf: ph::fmph::Function, keys: Box<[u64]>, vals: Box<[u32]> }
impl FrozenMap {
    fn get(&self, k: u64) -> Option<u32> {
        let i = self.mphf.get(&k)? as usize;
        (*self.keys.get(i)? == k).then(|| self.vals[i])
    }
}
```

## Adaptive Radix Tree (ART) & Spatial Keys

- **ART**: Node4 (52 B) / Node16 (160 B) / Node48 (656 B) / Node256 (2,064 B) + path compression + lazy expansion, `O(k)` ops, 8.1–52 B/key. Use `artmap` for concurrent ordered/prefix queries (beta—soak test before prod).
- **Spatial keys**: interleave coordinates into `u64` and store in `BTreeMap` / sorted `Vec` / ART. Mean key ranges scanned per random rectangle on a 256x256 grid:

| Rectangle | Hilbert (`lindel`) | Morton (`lindel` / `morton-encoding`) |
|---|---|---|
| 4x4 | 4.0 | 6.3 |
| 16x16 | 16.0 | 29.9 |
| 64x64 | 63.8 | 125.8 |

Prefer **Hilbert** for range-scan-heavy workloads (~2x fewer ranges), **Morton** when encoding speed matters most.
