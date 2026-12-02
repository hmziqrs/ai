# Concurrent maps, reclamation, and lock-free validation

## 1. Concurrent hash map chooser

Throughput in `conc-map-bench` (Mops/s @ 10 threads, directional):

| Map | ReadHeavy (`std` / `ahash`) | Exchange (`std`) | RapidGrow (`ahash`) | Notes |
|---|---|---|---|---|
| **scc** (`SccMap`) | 62.8 / **89.5** | **49.6** | **69.7** | Active; best write-heavy/mixed |
| **dashmap** | **63.9** / 75.5 | 39.7 | 54.4 | Ergonomic default (~20× over locked `CHashMap`); shards = `(cpus*4).next_power_of_two()`; skips top 7 hash bits |
| **papaya** | **Best** (own benches) | Slower (reclaim) | Slower | Lock-free `[AtomicU8]` metadata, `ResizeMode::Incremental(64)`, hyaline (`seize`) |
| **CrossbeamSkipMap** | 4.8 / 4.8 | 4.1 | 4.4 | Use only when ordered iteration or snapshots are needed |
| **CHashMap** (locked) | 3.2 / 3.2 | 2.4 | 2.4 | Baseline locked map |
| **flurry / contrie** | **Avoid** | **Avoid** | **Avoid** | `flurry` warns of load/memory issues; `contrie` is dormant |

## 2. Hasher-choice tree & reserve discipline

Swapping `SipHash` → `ahash` lifted `SccMap` +42% and `DashMap` +18%; benchmark map + hasher together.

1. **Untrusted / network keys** → `SipHash-1-3` (`std` default; ~22–29 ns vs ~4–6 ns for fast hashers).
2. **Trusted integers / compiler indexes** → `rustc-hash` (`FxHash`: add+mul+rotate; 2.x guards byte slices against zero collapse).
3. **Keyed in-process app maps** → `ahash` (AES when target feature enabled; not for persisted hashes or network DoS).
4. **Balanced default** → `foldhash` (`hashbrown` 0.15+ default; minimally DoS-resistant).
5. **Max portable throughput** → `rapidhash` (passes SMHasher/SMHasher3).
6. **Already-random integer keys** → `nohash-hasher` (`IntMap` / `BuildNoHashHasher`, identity).

- **Reserve discipline**: `hashbrown` uses power-of-2 buckets at 7/8 load (`with_capacity(100)` → 112) and **rehashes all keys on every growth** (H1 is not stored). Call `with_capacity(n)` / `reserve(diff)` before bulk inserts; empty maps allocate nothing (`cap == 0`).
- **SwissTable mechanics**: H1/H2 split, 16-byte control groups scanned via SSE2 `cmpeq` + `movemask` (~1/128 false positive), triangular probing.
- **Switch to `BTreeMap` or sorted `Vec`** for range scans, min/max, deterministic latency (no rehash spikes), or small `n` (binary search beats hashing).

## 3. Memory reclamation (SMR)

| Scheme | Crate | Use when | Tradeoff |
|---|---|---|---|
| **Epoch-based (EBR)** | `crossbeam-epoch` | Traverse-heavy (lists, trees, skiplists); `pin` ~7 ns | One slow/preempted thread stalls *all* reclamation; degrades when threads ≫ cores (`MAX_OBJECTS=64`, `PINNINGS_BETWEEN_COLLECT=128`, `COLLECT_STEPS=8`; `4` under miri) |
| **Hyaline** | `seize` | Latency-predictable readers (`papaya`'s choice) | Reference counts only on retired batches; competitive with EBR, bounded like HP |
| **Hazard pointers (HP)** | `haphazard` | Long-lived guards/iterators, eager retirement | Slower reads; `haphazard` has no release since 2023-12 |

## 4. Safe read-mostly structures

| Crate | Best when | Tradeoffs |
|---|---|---|
| **`arc-swap`** | Occasional `Arc` publish; short reader borrows (`load()`) or owned (`load_full()`) | Zero reader refcount traffic; writers costlier than `Mutex` |
| **`seqlock`** | Small `T: Copy` PODs (counters, configs) + rare writers | Readers retry on sequence mismatch; `AtomicCell` uses global lock pool for non-lock-free types |
| **`left-right` / `evmap`** | Whole-structure rebuilds under 1 writer | Wait-free read scaling; **~2× memory**, deterministic ops (replayed twice via oplog) |

## 5. SPSC ring-buffer ladder & validation

- **SPSC ring ladder** (power-of-2 capacity, bitmask wrap): mutex (12M ops/s) → aligned per-line atomics (35M) → `Relaxed` own-index + `Acquire`/`Release` peer-index (108M) → **cache peer index locally**, reload only on full/empty (**305M ops/s**, 25×). Verify with `perf stat -e cache-misses`.
- **Reclamation chooser**:
  - Traverse-heavy (lists/trees) → `crossbeam-epoch`.
  - Latency-predictable readers → `seize` (hyaline).
  - Long-lived guards/iterators → hazard pointers (`haphazard`, though dormant in Rust).
- **Validation**:
  - **`loom`** (`RUSTFLAGS="--cfg loom" cargo test --release`, `[target.'cfg(loom)'.dependencies]`): exhaustive for small core algorithms (1 node, 2 threads). **Not sound** for load-buffering; models `SeqCst` as `AcqRel` (possible false alarms; `fence(SeqCst)` works).
  - **`shuttle`**: randomized PCT scheduling; scales to full test suites with deterministic replay and wrappers for `tokio`, `parking_lot`, `dashmap`, `std::sync`.
  - Run **miri** + **TSan** in CI for `unsafe` seams.
