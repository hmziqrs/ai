# Concurrent maps, reclamation, and lock-free validation

Shared-state Rust: which concurrent map, which hasher, which reclamation scheme, which
read-mostly structure, and how to validate any of it. Provenance: **[author]** = the
crate/paper author measured their own work (the default for the benchmark tables; no
independent replication was found); **[3p]** = independent third party; **[source]** =
verified by reading the crate source at the versions in § 7; **[local]** = run on Apple M3
Max, rustc 1.99.1, 2026-11-05 (API and behaviour checks, no timing).

## 1. Concurrent hash map chooser

Benchmarks: conc-map-bench (bustle harness, a libcuckoo benchmark port; three workloads:
ReadHeavy 98/1/1, Exchange 10/40/40/10, RapidGrow 5/80/5/10), results committed by the
dashmap author on an Apple M1 Pro; figures below recomputed at 10 threads from the
author-committed CSVs (https://github.com/xacrimon/conc-map-bench). One machine, one author,
and papaya is not in this data, so treat it as directional.

| Map | ReadHeavy std | ReadHeavy ahash | Exchange std | RapidGrow ahash |
|---|---|---|---|---|
| SccMap (scc) | 62.8 | **89.5** | **49.6** | **69.7** |
| DashMap | **63.9** | 75.5 | 39.7 | 54.4 |
| Flurry | 58.0 | 60.7 | 15.5 | 13.3 |
| Contrie | 37.5 | 55.9 | 18.0 | 26.7 |
| Evmap | 18.4 | 24.3 | 1.3 | 1.8 |
| CrossbeamSkipMap | 4.8 | 4.8 | 4.1 | 4.4 |
| CHashMap (locked) | 3.2 | 3.2 | 2.4 | 2.4 |

(Mops/s @ 10 threads, [author].)

- **Read-heavy + tail-latency-sensitive → papaya.** Design: readers probe an atomic
  `[AtomicU8]` metadata array before touching heap entries; quadratic probing (a SIMD group
  probe was rejected, because atomic loads must be aligned); no shared length counter, with
  resize triggered by a probe limit (tends to ~80% load); tombstones never reused (the Cliff
  Click approach); **incremental resizing by default** [source: `ResizeMode::Incremental(64)`],
  because blocking resizes of big tables cost "hundreds of milliseconds or even seconds";
  hyaline reclamation via seize. Its own `BENCHMARKS.md` (conc-map-bench, Ryzen 9 9950X, ahash,
  mimalloc; SVG plots only) reports it winning read-heavy, falling short on update-heavy
  workloads from allocator pressure and reclamation, and keeping `insert` tail latency "a few
  orders of magnitude" below dashmap's [author].
  https://ibraheem.ca/posts/designing-papaya/
- **Write-heavy / mixed → scc or dashmap.** scc (codeberg, very active) won every cell above
  except ReadHeavy std.
- **Ergonomic default → dashmap**: 63.9 Mops/s read-heavy vs 3.2 for the locked CHashMap
  (~20×). Internals [source, `src/lib.rs`]: default shard count =
  `(available_parallelism() * 4).next_power_of_two()`; `with_shard_amount` panics on
  non-powers-of-two [local]; shard index is `(hash << 7) >> shift`, which skips the **top 7
  bits** (left for hashbrown's SIMD tag) and uses the bits just below them, so hashers with
  poor high-bit quality shard unevenly. Default (4× cores) suits read-heavy; more shards help
  write-heavy/oversubscribed at a memory cost.
- **Avoid:** flurry under load (its README now says it "suffers performance and memory usage
  issues under load" and points to papaya or dashmap, https://github.com/jonhoo/flurry); contrie
  (no release since 2019); CrossbeamSkipMap for hot lookups (EBR pointer chasing, 13× off
  DashMap on reads; fine for ordered/snapshot needs).

**The hasher rivals the map.** In the same suite, swapping std SipHash→ahash lifted SccMap
62.8→89.5 (+42%) and DashMap +18%, so choose map and hasher together, and benchmark the pair.

## 2. Hasher-choice tree (throughput vs DoS resistance)

The rule the tree hangs on: a fast keyed hasher was proposed for std
(https://internals.rust-lang.org/t/a-new-default-hasher-for-hashmap/9747) and has not replaced
SipHash; one reply there reads "Please, don't replace SipHash with aHash (or any PRF which has
not received proper peer review)". std keeps SipHash-1-3, the default since Rust 1.11 (PR
#33940), which the release notes describe as faster but "believed to provide sufficient
protection from collision attacks".

1. **Untrusted keys** (network input, attacker-influenced strings) → SipHash-1-3 (std default).
   Cost: ~22–29 ns vs foldhash-f's ~4.4–6.2, geometric mean across its hash-table benchmarks
   [author, orlp/foldhash tables, M2 and Xeon, Rust 1.80.1].
2. **Trusted in-process, integer-heavy** (compilers, indexes) → **FxHash** (`rustc-hash`).
   rustc-measured [author, nnethercote perf book]: fnv→fx "speedups of up to 6%", fx→ahash
   "slowdowns of 1-4%", fx→SipHash "slowdowns ranging from 4-84%". A single integer is one add,
   one multiply and a final rotate [source]. rustc-hash 2.x is a polynomial hash with a rotation
   finish, and guards byte-slice hashing against zero collapse [source].
   https://nnethercote.github.io/perf-book/hashing.html
3. **Keyed app maps** → **ahash** (AES on x86/aarch64 when compiled with the target feature, with
   no runtime detection; passes SMHasher; its README says not for network use or persisted
   hashes).
4. **Balanced default** → **foldhash**, hashbrown's default hasher since 0.15.1; "minimally
   DoS-resistant", and its README says it does not claim resistance against interactive attackers.
   https://github.com/orlp/foldhash
5. **Max portable throughput** → **rapidhash** ("the fastest hash to pass all SMHasher and
   SMHasher3 tests" [author]).
6. **Already-random integers** → **nohash-hasher** (identity), via `nohash_hasher::IntMap` or
   your own `BuildNoHashHasher`.

**Reserve discipline:** hashbrown buckets are powers of two at 7/8 load (`capacity_to_buckets`
in `src/raw.rs`; `with_capacity(100)` gives capacity 112 [local]) and **every growth event
rehashes every stored key** (H1 is not stored), so `with_capacity(n)` / `reserve(diff)` before a
bulk insert is the cheapest fix in this space. Empty maps allocate nothing [local: capacity 0],
so don't pre-allocate maps that may stay empty.

**Switch to BTreeMap / sorted-Vec instead** when you need sorted iteration, range scans, min/max
or predecessor/successor, or deterministic latency (hashbrown growth is a full-rehash spike; std
collections docs). Small n → sorted `Vec` + binary search: no hasher, no pointer chasing.

**SwissTable mechanics** (why the table itself is rarely the problem): H1/H2 split, 16-byte
control groups scanned with one SSE2 cmpeq+movemask (~1/128 per-slot false positive),
triangular-number probing, mirrored control bytes for wrap-free group loads. AVX deliberately
skipped: "the probability of finding a match drops off drastically after the first few buckets"
(`src/control/group/mod.rs`). Cross-language validation: Go 1.24's Swiss maps are up to 60% faster
in microbenchmarks but ~1.5% geomean in full applications [vendor, https://go.dev/blog/swisstable].
The SIMD angle is cataloged in `rust-simd-crates` ("Horizontal SIMD"). Preprint to watch:
MultiTable (arXiv 2609.39233) claims 2.1× hashbrown's throughput and load factors up to 0.9999
[author, unvalidated].

## 3. Reclamation: EBR vs hazard pointers vs hyaline

The canonical crossbeam essays (design lives in GitHub issues):

- **crossbeam#221 "Mustardwatching"** (2018, still open): the granularity of hazards is "one of
  the most important design choices" in an SMR scheme. EBR = coarse (advertise an epoch; `pin` ≈
  7 ns, `defer` ≈ 17 ns, `flush` ≈ 110 ns [author]; one long-pinned thread delays *all*
  reclamation; degrades when threads ≫ cores or readers get preempted). HP = fine (per-pointer
  publication; aggressive reclamation, slower reads). The proposed hybrid cost 5.5× on flush
  (110→608 ns).
  https://github.com/crossbeam-rs/crossbeam/issues/221
- **crossbeam-rs/rfcs#25**: "Traversing a linked data structure is almost certainly faster using
  EBR"; HP for long-lived guards (iterators, wait-free queues) and eager retirement. Pinning ≈
  protecting in cost.
  https://github.com/crossbeam-rs/rfcs/issues/25
- **crossbeam-epoch internals** [source, `src/internal.rs`]: thread-local bags of MAX_OBJECTS=64
  deferred objects; epoch advancement attempted every PINNINGS_BETWEEN_COLLECT=128 pins,
  collecting COLLECT_STEPS=8 bags; MAX_OBJECTS drops to 4 under miri and crossbeam's sanitize
  builds.

**Rust crate status (checked 2026-11-05):** hazard pointers **never landed in crossbeam** (repo
tree has no hazard path). The HP crate is jonhoo's **haphazard** (P1121R3/folly-style), with no
release since 2023-12 (https://github.com/jonhoo/haphazard). The active frontier is **seize**
(ibraheemdev, https://github.com/ibraheemdev/seize): implements **hyaline** (arXiv 1905.07903),
where reference counters exist only for retired batches, so reclamation is naturally balanced; its
README claims performance competitive with epoch-based schemes and memory efficiency similar to
hazard pointers [author]. papaya's essay rejects reference counting ("similar in cost to a
reader-writer lock", since every access modifies shared memory), and notes that under EBR a single
slow thread can block reclamation for a whole epoch.

**Chooser:** traverse-heavy structures (lists/skiplists/trees) → crossbeam-epoch (EBR). Long-lived
guards/iterators or bounded memory → hazard pointers (haphazard; thin in Rust, so budget the
risk). Latency-predictable readers → hyaline (seize). Threads ≫ cores → EBR degrades; prefer
HP/hyaline.

## 4. Read-mostly structures without unsafe

- **seqlock** (Amanieu, based on the Linux kernel's seqlock; no release since 2023): readers retry
  on sequence-counter mismatch; writers serialize on a parking_lot lock. **`T: Copy` only**, so
  counters, sensor snapshots, config PODs. Its README says it can be two orders of magnitude faster
  than `RwLock` in certain situations [author]. `crossbeam_utils::AtomicCell` is related but
  different: non-lock-free types (`is_lock_free()` to check) share a **global pool of seqlocks**
  keyed by address, with one optimistic read before falling back to the write lock [source], so
  unrelated cells can contend.
  https://github.com/Amanieu/seqlock
- **arc-swap**: the production RCU pattern. `load` **borrows** through per-thread slots, so no
  refcount traffic and no contention with other readers. Readers are always lock-free and
  wait-free most of the time; `load_full` clones when you'll hold it; thread-local `Cache` for more
  speed at staleness cost. Writers are costlier than an uncontended Mutex, which is fine because
  writers are rare. Docs refuse absolute numbers (in-repo benches are "very unscientific").
  https://github.com/vorner/arc-swap
- **left-right** (jonhoo) + **evmap**: single-writer double-buffer. Readers deref through a guard
  that updates a local epoch counter (two cache-line invalidations for readers per writer flip); the
  writer applies ops to the idle copy *and* an oplog, then `publish()` = pointer swap + wait for
  reader epochs + replay the oplog (every op applied twice). Wait-free reads that "scale linearly
  with the number of cores" in the absence of writes [author]; costs: ~2× memory, ops must be
  deterministic or copies diverge, single writer, writes slower than direct mutation. evmap reframes
  it as eventual consistency you control (readers see ops preceding the last `publish` [local]); in
  the shootout above it is mid-pack (18.4 Mops/s read-heavy @10t), so the pattern wins read scaling,
  not absolute map throughput.
  https://docs.rs/left-right/latest/left_right/

**Chooser:** publish-an-Arc-occasionally, short reader borrows → arc-swap `load`; readers must
own/hold → `load_full`; whole-structure rebuilds under one writer → left-right (evmap for a map API);
small `Copy` POD + rare writer → seqlock.

## 5. SPSC/MPMC ring buffers: the measured ladder

Author-optimized C++ SPSC ring [david.alvarezrosa.com, Intel Core Ultra 5 135U, cores pinned]: mutex
**12M ops/s** → lock-free atomics on per-cache-line-aligned indices **35M** → acquire/release tuning
(own-index loads can be `Relaxed`) **108M** → cache the peer's index locally, reload only on
full/empty **305M ops/s**, **25× total**. Rules: power-of-two capacity (mask, not branch or modulo);
`perf stat -e cache-misses` shows the peer-index cache working.
https://david.alvarezrosa.com/posts/optimizing-a-lock-free-ring-buffer/

Adjacent datapoints [author]: a C MPMC ring with 128-bit cells + FAA ticketing reports up to ~18
Mop/s at 1:1 and ~1–3 Mop/s at 8 threads (https://h4x0r.org/ring/; no crossbeam comparison). A Zig
per-producer MPSC ring reports 514 M msgs/s single-item at 8P1C vs 14 M for a CAS queue and 4 M for a
mutex, and in its batch path says coordination is <0.1% of time with the `@memset` fill dominating
(https://github.com/boonzy00/ringmpsc).

## 6. Validation: loom vs shuttle (+ miri/TSan)

- **loom** (tokio-rs; no release since 2024-04, repo still active): exhaustive exploration under the
  C11 model with CDSChecker-style reduction. README's own honesty: **not sound**, because some
  load-buffering executions are not explored ("there can be a bug in the checked code even if Loom
  says there is no bug"), and SeqCst accesses are treated as AcqRel (false alarms possible;
  `fence(SeqCst)` is supported). Run via `RUSTFLAGS="--cfg loom" cargo test --test X --release`
  [local: this command caught the README's buggy increment]. Declare the dependency under
  `[target.'cfg(loom)'.dependencies]`.
  https://github.com/tokio-rs/loom
- **shuttle** (awslabs, active): randomized scheduling + PCT (Burckhardt et al.); "not sound", but it
  "scales to much larger test cases than Loom"; the README's two-thread race example is detected "with
  extremely high probability (over 99.9999%)"; failures reproduce deterministically; ships wrappers for
  tokio, rand, parking_lot, dashmap, `std::sync` and `std::collections`.
  https://github.com/awslabs/shuttle
- **Rule:** prove small core algorithms (one node, two threads) with loom; fuzz whole test suites with
  shuttle; run miri/TSan in CI for the unsafe seams (crossbeam-epoch itself sets MAX_OBJECTS=4 under
  miri and carries explicit TSan-compatibility fixes in 0.9.19 and 0.9.21).

## 7. Crate status table (crates.io, checked 2026-11-05)

| Crate | Ver / date | State |
|---|---|---|
| crossbeam-epoch | 0.9.21 / 2026-09 | maintained |
| crossbeam-channel | 0.5.17 / 2026-09 | maintained |
| crossbeam-deque | 0.8.8 / 2026-09 | maintained |
| kanal | 0.1.1 / 2025-03 | few releases |
| flume | 0.12.0 / 2025-12 | casual maintenance mode |
| dashmap | 6.2.1 / 2026-05 | active |
| papaya | 0.2.5 / 2026-08 | active |
| scc | 3.8.8 / 2026-09 | active (codeberg) |
| left-right | 0.11.8 / 2026-07 | active |
| evmap | 11.0.0 / 2025-10 | maintained |
| arc-swap | 1.9.3 / 2026-10 | active |
| seize | 0.5.1 / 2025-09 | maintained |
| hashbrown | 0.17.1 / 2026-05 | active |
| foldhash | 0.2.0 / 2025-08 | maintained |
| flurry | 0.5.2 / 2024-11 | maintained; README advises papaya/dashmap |
| seqlock | 0.2.0 / 2023-03 | no recent release |
| contrie | 0.1.4 / 2019-07 | dormant |
| haphazard | 0.1.8 / 2023-12 | no recent release |
| loom | 0.7.2 / 2024-04 | slow release, repo active |
| shuttle | 0.9.9 / 2026-10-29 | active |
