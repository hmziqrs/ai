---
name: rust-superopt
description: Entry point whenever the user wants Rust faster and the right lever isn't obvious — use when they say "make this Rust loop faster", "why is this Rust code slow", "optimize this crate/service", "improve throughput/latency", "set up PGO/BOLT/benchmarking", or "profile this Rust binary", or ask about struct layout/padding, niche sizes, Copy vs Clone, generics vs dyn, Arc-vs-clone costs, or which container (Vec/BTreeMap/IndexMap/SmallVec). Benchmarks first, triages compute vs memory vs lock vs IO (Amdahl), owns measurement discipline, release-profile hygiene, per-platform release flags (x86_64 baselines, macOS, WebAssembly), and whole-binary codegen tooling (PGO/BOLT), then routes to the matching sub-skill. Does NOT fire on the sub-skills' specific phrases — crate swaps ("which SIMD crate"), vectorization diagnosis ("why didn't my loop vectorize"), thread pinning/cache mechanics ("false sharing", "NUMA"), service architecture ("thread-per-core", "sharded design"), string types ("String vs Box<str>"), compact sets ("roaring bitmap vs bitset"), the wire stack ("tune hyper", "which serialization format"), or embedded storage ("fjall vs redb") route straight to rust-simd-crates / rust-simd-kernels / rust-parallel-cache / rust-fast-architecture / rust-string-perf / rust-succinct-structures / rust-service-comms / rust-embedded-storage.
---

# Rust Super-Optimization — Triage, Measurement, Routing

This is the router for "make it faster" requests plus the owner of everything
that must be true regardless of which lever wins: a trustworthy baseline,
release-profile hygiene, and honest measurement. Do four things, in order:

1. **Verify the build is even worth measuring** (Step 0 — release hygiene).
2. **Benchmark to get a baseline and define the target** (Step 1).
3. **Triage where the time actually goes** — compute, memory, lock, or IO
   (Step 2). Amdahl caps the whole exercise: an 8× faster kernel that is 10%
   of runtime is a ~1.1× overall win.
4. **Route to the sub-skill that owns the lever** (Steps 3–4), or apply the
   whole-binary tooling this skill owns directly (PGO, BOLT).

## Step 0 — Release-profile hygiene (before any measurement)

Never optimize or benchmark a debug build. Facts to check first:

- Cargo's release profile defaults to `opt-level = 3`, and LLVM only
  autovectorizes at opt-level 2 and 3 — measured on rustc 1.99.1/LLVM 23.1.1:
  vector instructions present at 2/3, **zero** at 0, 1, s and z. Plain
  `cargo build --release` already tries; if someone benchmarks `cargo run`
  without `--release`, the conversation ends there.
- `opt-level = "z"` prevents inlining (simdutf8 documents this explicitly) —
  never size-optimize a hot path you are trying to speed up.
- SIMD-heavy crates crawl in dev profiles: zune-jpeg's intrinsics perform
  poorly in debug builds; set `opt-level = 3` for that package in dev/test
  profiles when benchmarking through them.
- A known-fast production reference point: SpacetimeDB's release profile is
  `opt-level 3`, thin LTO, `codegen-units 16`, `overflow-checks false`.
  (Their ~300k TPS figure is vendor-published, not independently
  reproduced.) For microbenchmark A/B comparisons, additionally pin
  `codegen-units = 1` and `lto` in `[profile.bench]` so codegen differences
  don't masquerade as algorithm differences — then re-measure the winner at
  your real profile, because numbers at this one don't predict it.
- `-C target-cpu=native` targets the host: fine for local experiments,
  **non-distributable** — binaries "almost certainly crash" on other
  machines (zlib-rs README wording). `-C target-cpu=x86-64-v2/v3/v4` is the
  shippable middle ground when you know your CPU floor (RHEL 10 requires v3;
  Ubuntu 26.04 offers it as an optional variant). Flags per target, including
  macOS and WebAssembly: `references/release-flags.md`.
- Project-wide flags belong in `.cargo/config.toml`, not in per-command
  invocations that teammates won't repeat. Prefer
  `target.<triple-or-cfg>.rustflags` over `build.rustflags`: cargo-pgo
  overrides `[build]` flags. Cargo's flag sources are mutually exclusive, so
  a `RUSTFLAGS` environment variable discards the config flags entirely.

## Step 1 — Benchmark before touching code

- Write a criterion benchmark for the current implementation and record the
  number. The current (scalar) implementation stays in the codebase forever
  as the correctness oracle. Skeleton and hygiene rules:
  `references/measurement.md`.
- Define the target up front ("2× on the parse path", "p99 < 10 ms") and
  **stop the moment you hit it**. Every further rung of the ladder costs
  maintainability; a satisfied target is a finished optimization.
- Treat changes inside criterion's noise band as no change. Save and compare
  against baselines (`cargo bench -- --save-baseline main`, then
  `--baseline main`).
- **Budget variance before trusting any delta** (production evidence:
  Dropbox took measurement variability 60% → <5% before its gates worked; a
  2% gate on a 2.66%-CoV shared CI runner fires ~45% false positives —
  CodSpeed's measurement of their own runners, vendor-reported). Gate
  against rolling history (≥4σ vs the previous ~40 runs), aggregate
  min-of-k, and size thresholds to the measured runner CoV. Full gate-design
  methodology, plus the microbenchmark→production validation loop (the +45%
  LTO/PGO/BOLT microbench that moved nothing in Sentry's production CPU):
  `references/measurement.md`.
- **Put benchmarks in a separate workspace member** — Rust inlines freely
  within a crate, but across crates only `#[inline]` functions, generics, and
  small leaf functions unless LTO is on, so in-crate benches can overstate
  library speed (Gungraun best-practices). And know what criterion's verdicts
  mean (100k bootstrap samples, ±1% default noise threshold; outliers flagged
  by modified Tukey fences, never removed). Both are in
  `references/measurement.md`.

### Cold-state benchmarking

A hot microbenchmark (data + code already in L1/L2) measures a world that
does not exist inside a real program, where your kernel is entered with a
cold i-cache and a cold branch predictor. The methodology reference is
sort-research-rs: its cold benchmarks run a step before each measurement that
overwrites prediction state
([`benches/trash_prediction.rs`](https://github.com/Voultapher/sort-research-rs/blob/main/benches/trash_prediction.rs):
~4,000 generated jump-heavy functions plus a real syscall). Its author calls
hot benchmarks "arguably of little value". The gap is negligible past ~1e3
elements, but the small-N regime is where real sorts live: profiling in the
driftsort design doc puts 95+% of `slice::sort` inputs at len ≤ 20.

Two more rules from the same writeups: report **symmetric relative speedup**
(1.5x = A faster, −1.5x = B faster) so wins and losses cancel instead of
compounding, and distrust static simulators. llvm-mca predicted 6.11
cycles/iter where two to three were measured; uiCA was closer here, but the
writeup warns it can be unreliable too. Read the machine code and measure.

Sources: [lomcyc partition](https://github.com/Voultapher/sort-research-rs/blob/main/writeup/lomcyc_partition/text.md),
[low-cardinality sorting](https://github.com/Voultapher/sort-research-rs/blob/main/writeup/unreasonable/text.md),
[driftsort](https://github.com/Voultapher/sort-research-rs/blob/main/writeup/driftsort_introduction/text.md).

## Step 2 — Triage: compute vs memory vs lock vs IO

Amdahl first: the overall speedup is capped by the fraction of time you do
*not* improve. Pick the bucket from evidence, not vibes:

| Evidence | Bucket | Lever lives in |
|---|---|---|
| Hot loop, high IPC, few cache misses, per-thread throughput holds as threads are added | **Compute** (instruction throughput) | rust-simd-crates (swap an accelerated crate) or rust-simd-kernels (autovec / hand SIMD) |
| Time per element grows with input size; speedup collapses once working sets exceed L2; high `cache-misses` | **Memory** (bandwidth/latency) | rust-parallel-cache (layout, blocking/tiling, SoA, prefetch); RAM footprint of huge integer sets → rust-succinct-structures; string-heavy structs → rust-string-perf |
| Threads idle while one runs; throughput stops scaling with cores; time spent in `Mutex`/atomics/syscall wait | **Lock/contention** | rust-fast-architecture (single-writer, sharding, lock downgrade) — mechanics like false-sharing padding are rust-parallel-cache |
| Latency dominated by syscalls, network, fsync; CPU mostly idle | **IO** | rust-fast-architecture (group commit, write-behind, batching); HTTP/gRPC/serialization costs → rust-service-comms; durable local storage → rust-embedded-storage |

How to get the evidence, per OS (full tool transcripts in
`references/measurement.md`):

- **Linux**: `perf stat -e cache-references,cache-misses` for the memory
  bucket; `perf` sampling / flame graphs for compute hotspots; `perf c2c`
  for false sharing.
- **macOS**: Instruments **CPU Counters** template via
  `xcrun xctrace record` (works on Apple Silicon; the old `instruments` CLI
  is gone), or `mperf` (root-only) / `darwin-kperf` for PMU counters.
- **Any OS**: Tracy for frame/span-level timelines (SpacetimeDB's production
  stack is Tracy + Prometheus + jemalloc pprof).
- **Linux and Intel Macs only** (Valgrind has no arm64 macOS port): a cache
  model via `valgrind --tool=cachegrind --cache-sim=yes` — the flag is
  required since it defaults to off, and the model approximates an AMD Athlon
  from around 2002.

One caution before assuming the lever: SpacetimeDB reaches ~300k TPS
(vendor) on one machine with **no first-party SIMD and no io_uring in its
Rust crates** — their grep-verified one SIMD decision is a comment *deferring*
`varint-simd`. The ceiling is often architectural, not instructional. Their
contention math: a ~3 µs critical section admits ~300,000 TPS on a hot key;
a ~1 ms distributed critical section admits ~1,000 TPS — the single-threaded
solution is 300x more "scalable" in that scenario. If the profile says lock
or IO, more instructions per clock is not the answer.

## Step 3 — The lever ladder (try in order, re-benchmark after each)

Cheapest and least invasive first; stop as soon as the target from Step 1
is met.

| # | Lever | Route to | Why here |
|---|---|---|---|
| 1 | **Swap an accelerated crate** — memchr, simd-json, blake3, flate2+zlib-rs, crc32fast, RustCrypto aes, httparse already in your tree | `rust-simd-crates` | A dependency-line change beats a kernel rewrite; the mainstream 2026 crates are runtime-dispatched and stable-Rust — with exceptions: sonic-rs silently falls back to scalar without `-C target-cpu=native`, xxhash-rust/glam/wide are compile-time, jiter is compile-time at baseline width. rust-simd-crates owns that list |
| 2 | **Fix autovectorization** — loop shape, provable bounds/alignment, `chunks_exact`, `algebraic_add` (stable since Rust 1.98) for float reductions | `rust-simd-kernels` | Zero new dependencies; verify with cargo-show-asm, don't assume |
| 3 | **Cut the allocation rate, shrink the types** — DHAT/dhat-rs first, then SmallVec/ArrayVec, `with_capacity`, `clone_from`, `Cow`, workhorse collections cleared and reused; keep hot by-value types ≤128 B, because larger copies become a `memcpy` call (per-target cutoffs in the Types section) | here (string types → `rust-string-perf`; huge integer sets → `rust-succinct-structures`) | The perf book's rustc-derived heuristic: cutting 10 allocations per million instructions gives ~1% runtime. No other rung covers allocation rate or type size. [Heap allocations](https://nnethercote.github.io/perf-book/heap-allocations.html), [type sizes](https://nnethercote.github.io/perf-book/type-sizes.html) |
| 4 | **Parallelize** — rayon `par_iter` across independent items | `rust-parallel-cache` | Multiplies whole-runtime throughput when the work is actually independent |
| 5 | **Cache & affinity** — layout, 128 B padding / `CachePadded`, blocking, pinning, NUMA first-touch | `rust-parallel-cache` | False sharing is the measured multiplier: packed vs per-line is ~7–18× across six sessions on one M3 Max; latest run 2026-11-05 on rustc 1.99.1 measured 7.0–7.5× (packed 7.9–8.5, CachePadded 1.05–1.18 ns/op) |
| 6 | **Hand-written SIMD** — portable crates (pulp / fearless_simd / wide) then arch intrinsics + runtime dispatch | `rust-simd-kernels` | Last resort for compute the compiler can't already do; verification mandatory |
| 7 | **Architectural change** — sharding, single-writer, group commit, colocate compute with data | `rust-fast-architecture` (service shape); storage-engine and durability changes → `rust-embedded-storage`; wire-stack changes → `rust-service-comms` | The SpacetimeDB/TigerBeetle class of win; biggest blast radius |

Whole-binary levers that no sub-skill owns — apply them from here:

- **PGO** (profile-guided optimization): stable and practical via cargo-pgo
  — `cargo pgo build`, run a representative workload, `cargo pgo optimize`.
  Needs a matching `llvm-profdata` (`rustup component add llvm-tools`). Flag
  canon and gotchas: `references/codegen-tooling.md`.
- **BOLT**: ~2–5% cycles for the LLVM inside rustc on top of PGO (Kobzol's
  figure), requires `-Wl,-q` at link, and is Linux-only by design — from a
  Mac, run it in Docker/Linux CI.

## Step 4 — Routing table

Route the moment the user's phrasing (or your triage) matches a sub-skill's
specialty; do not answer those questions here:

| User says / finding is | Go to |
|---|---|
| "use simd_json instead of serde", "is there a crate that does X with AVX2/NEON", "which SIMD crate", "why is my serde_json/regex path slow" | **rust-simd-crates** |
| "why didn't this vectorize", "hand-write an AVX2/NEON/AVX-512 kernel", "multiversion this", "port these C intrinsics", "is AVX-512/SVE/AMX stable" | **rust-simd-kernels** |
| "parallelize with rayon", "false sharing", "NUMA/first-touch", "pin these threads", "cache-friendly layout/blocking", "keep this off the E-cores", "my rayon pool is slow" | **rust-parallel-cache** |
| "thread-per-core", "share-nothing/sharded design", "single-writer vs MVCC", "reduce lock contention", "group commit", "how does SpacetimeDB/TigerBeetle go so fast", "glommio vs monoio vs compio vs tokio" | **rust-fast-architecture** |
| "should this kernel go to the GPU" (wgpu/CUDA/Metal), "wgpu vs cudarc vs CubeCL", "GPU offload break-even" | **rust-simd-kernels** (owns the GPU-offload decision rule) |
| "which sort", "radix vs comparison sort", "top-k / partial sort" | **stay here** (Sorting quick rules below) |
| "why is Option/enum this big", struct padding/layout, niche optimization, "should this be Copy", "generics or dyn", "Arc or clone", "SmallVec worth it", "BTreeMap or sorted Vec", which container | **stay here** (Types, indirection, and containers below) |
| "roaring bitmap vs bitset vs HashSet", "rank/select", "Elias-Fano", "MPHF"/"perfect hash for frozen keys", "ART", millions of integer keys making RAM the bottleneck | **rust-succinct-structures** |
| "String vs Box<str> vs Arc<str>", "CompactString vs SmolStr", small-string optimization, "intern these strings", "to_lowercase vs to_ascii_lowercase" | **rust-string-perf** |
| "tune hyper", "why is my HTTP/2 slow", "tonic vs connect", "which serialization format", router/middleware overhead | **rust-service-comms** |
| "fjall vs redb vs LMDB vs SQLite", "tune my LSM", "mmap or pwrite", "do I need fsync", durable local state | **rust-embedded-storage** |
| "set up PGO/BOLT", "benchmark this properly", "profile this binary", release flags per platform, generic make-it-faster with no obvious lever | **stay here** |

## Sorting quick rules (Rust ≥ 1.81)

Rust 1.81 ([#124032](https://github.com/rust-lang/rust/pull/124032)) replaced
the std sorts with stable **driftsort** (`slice::sort`) and unstable **ipnsort**
(`slice::sort_unstable`): adaptive, with expected O(N·log K) comparisons for K
unique values. Author-measured on Zen 3 against the old stable sort: ~2.4× on
random `u64` for N in 1e4..1e6, and ~13× and ~17× on two low-cardinality
patterns at N=1e6. `select_nth_unstable*` reuses the same partition code.
Consequences for users:

- Don't hand-roll a comparison sort, and don't write comparators that violate
  total order: the new sorts detect this with high chance and panic (std's docs
  say "may panic"). That is a diagnostics upgrade, not a regression.
- 95+% of real `slice::sort` calls have len ≤ 20 and hit a dedicated inlined
  insertion sort, so pushing tiny slices through indirection is pure overhead.
- Scalar keys at large N: **radsort** (stable LSB radix, O(n) best and worst)
  can be "several times faster" on hundreds of elements or more, and worse on
  short slices and 16-byte keys [author-reported]. A domain-specific counting
  sort reached ~2.6× over `sort_unstable` on L3-sized input with 4 distinct
  values [derived from the author's ~1.7 billion vs ~660 million elements/s],
  but when the cardinality assumption breaks it gives *silently wrong output*
  (branchless counters, phf) or panics (`match`). Think twice before replacing
  std with something home-grown.
- Top-k / order statistics: `select_nth_unstable*`, never a full sort.
- Binary-size-constrained targets: tiny-sort (320 bytes for its heapsort vs
  3,848 bytes for `sort_unstable`, stripped-binary delta) [author-reported].

Sources: [driftsort](https://github.com/Voultapher/sort-research-rs/blob/main/writeup/driftsort_introduction/text.md),
[low-cardinality sorting](https://github.com/Voultapher/sort-research-rs/blob/main/writeup/unreasonable/text.md),
[radsort](https://github.com/JakubValtar/radsort),
[tiny-sort](https://github.com/Voultapher/tiny-sort-rs).

## Types, indirection, and containers

Rung 3's territory, with measured decision rules. Timing figures in this section
are `[local]`: one Apple M3 Max, rustc 1.98.1, not reproduced elsewhere, so treat
them as orders of magnitude. Sizes, allocation counts, and copy cutoffs were
re-checked on rustc 1.99.1 (2026-11-05). Sources are at the end.

**Layout.** Default `repr(Rust)` already reorders fields to kill padding —
`{u8, u64, u8}` is 16 B vs 24 B under `repr(C)` (arrays of it −33%) — so
never hand-sort fields. Reordering is per-type, not global: a nested hot
struct keeps its inner trailing padding, so flatten it. `repr(C)` only at FFI
boundaries; FFI packed wants `#[repr(C, packed)]`.

**Niches.** `Option<T>` is guaranteed same-size/ABI as T only for `Box`,
`&T`, `&mut T`, fn pointers, `NonZero*`, `NonNull`, and transparent
wrappers of these — the exact list for which `Some(t) ↔ t` transmutes are
sound. Raw pointers have **no** niche (`Option<*const u8>` = 16 B).
Enums with more than 2 variants do not niche-pack off a single-value niche
(rustc needs one tag location — `enum {A(&u64), B, C}`, one payload plus
two unit variants, stays 16 B; even 7 unit variants alongside a `&u64`
payload stay 16 B), but payload-in-discriminant works
(`enum {A(NonZeroU32), B}` = 4 B)
and bool niches stack (`Option<Option<bool>>` = 1 B). Adding `#[repr(u8)]`/
`repr(C)` to a *fieldful* enum kills the null-pointer optimization (8→16 B).
Verify with a `size_of` probe binary or
`RUSTFLAGS="-Zprint-type-sizes" cargo +nightly build` — don't assume.

**Copy/Clone and the memcpy threshold.** Derived `Clone` is field-wise with
`#[inline]`; after inlining it lowers to the same loads/stores as a `Copy`
clone — Copy is a semantic choice, not a codegen lever. A clone of a local
that is only projected is elided entirely (SROA). Above an LLVM per-target
cutoff a real `memcpy` libcall is emitted. Measured for 8-aligned arrays at
`opt-level=3`: **128 B on x86_64, 256 B on aarch64, 64 B on riscv64gc**. At
`opt-level=z` aarch64 drops to 64 B. Byte-aligned `[u8; N]` matches on x86_64
and aarch64, but calls `memcpy` from 16 B on riscv64gc. Keep hot by-value-copied
types ≤128 B for portability.

Since rustc 1.73 by-value arguments carry the alignment that lets LLVM forward
the copy away ([#112157](https://github.com/rust-lang/rust/pull/112157)).
Measured on x86_64 and aarch64 with a 512 B struct: forwarding a by-value argument
and moving a fresh local into a call emit no `memcpy`, while building the value
from a reference or moving a local whose address escaped does. Confirm on your
target: `rustc -O --emit=asm` + grep for the memcpy call.

**Generics vs `dyn`.** The indirect call itself measured free (100M
non-inlinable calls: generic 81.07 ms vs dyn 81.11 ms); the tax is the
opaque boundary blocking inlining and constant folding — with an inlinable
body, static dispatch let LLVM delete the whole 100M-iteration loop while
dyn paid the full ~81 ms. Monomorphization price: 200 instantiations of one
fn ≈ 10× `.text` and ~2.9× compile time vs the dyn build. Middle path: thin
generic wrapper + non-generic inner fn (the `std::fs::read` pattern); find
over-instantiation with `cargo llvm-lines`. Cross-crate inlining happens
even *without* `#[inline]` for small leaf functions (0 calls, 0 landing
pads, ≤100 statements — rustc's `cross_crate_inline_threshold`), except under
incremental compilation; `#[inline(never)]` always overrides.

**Indirection price list** (clone+drop pair or per-op, uncontended): raw
copy 0.34 ns < `Rc` 1.4 < `Arc` 3.8 < malloc+free pair 14–77 ns. Whether copying
beats sharing depends on whether the copy allocates. **An inline `[u8; N]` copy beats
`Arc` clone+drop up to about 128–256 B** (3.6 ns at 128 B, 6.7 ns at 256 B, vs `Arc`
6–9 ns). **A heap clone never did**: `Vec<u8>` clone+drop pays malloc+free plus ~35 B/ns,
so it took 35–55 ns up to 256 B and 144–172 ns at 4 KiB, vs 7–11 ns for `Arc<[u8]>`
[local, timing: rustc 1.99.1, M3 Max with other work running]. `Arc` refcount under
8-thread contention:
~66 ns/op (**~17× collapse**) — clone where it will be dropped, never
speculatively in a loop. Handles: `Vec<u8>` 24 B, `Box<[u8]>`/`Arc<[u8]>`/
`Box<str>` 16 B, `Bytes` 32 B; avoid `Arc<Vec<u8>>` (two dependent loads +
two allocations). A boxed field costs +44% on touch-every-field scans even
in the best case — box only rare-huge enum variants, recursive types, and
trait objects. Random dependent loads cost 10.9 ns/hop vs 0.44 ns
prefetchable. Small-vec: exact-fit `SmallVec` 4.7× faster than growing a
`Vec` (the gap is one malloc+free), a **spilled** SmallVec is a worse Vec,
`ArrayVec` when the max is exactly known. Inside one arena/graph: (u32 key
+ generation) slotmap beats `Rc<RefCell<T>>` webs.

**Containers.** Vec growth is exact doubling (floors 8/4/1 elements by item
size) — folly's FBVector doc (vendor) calls factor 2 "rigorously the worst
possible": each new chunk is larger than all previously freed chunks
combined, so growth never reuses its own memory, whereas 1.5× lets freed
blocks serve later growth after ~4 reallocations (under simplifying
allocator assumptions; std Vec stays 2×). Blind pushes of 1M `u64` make 19
allocations vs 1 with `with_capacity`, and cost 2.4× the time. Build-once/
read-many map: sorted Vec + `binary_search` beat `BTreeMap` at **every**
warm-lookup size measured (3.0 vs 15.9 ns @65 … 49.8 vs 183.0 ns @1M entries)
— the crossover is mutation, not lookup size. Memory for 1M `u64→u64` entries
vs a 16 MB `Vec<(u64, u64)>`: `BTreeMap` built by `collect` from sorted input
is 18.2 MB in 90,915 allocations (×1.14), random inserts 26.3 MB (×1.65), sorted
one-by-one inserts 34.3 MB (×2.14). `IndexMap` vs `HashMap` (same hasher):
lookups 1.7× slower, iteration 7.8× faster, +20% memory — pick it for
insertion-order/indexed access or iteration-heavy work. Never `Vec::insert(0)`
in a loop: each insert is O(n), ~3,700× worse than `VecDeque::push_front` in the
run measured; one-shot bulk reversal is push + `reverse()` (2.3× faster than a
push_front loop). SoA pays on selective-field iteration over big elements
(4.3–4.4× at 240 B/element, parity measured at 16–24 B/element, push/pop slower);
`Vec<(u64, u8)>` vs split `Vec<u64>` = 2× on the u64 scan. The ECS
generalization (bevy): group by access-signature, store columnar, pay the
copy on signature change.

**ZSTs.** `Vec<ZST>` never allocates (capacity saturates at `usize::MAX`;
`with_capacity` is a no-op) and slice iteration compiles to length
arithmetic — encode state machines/proofs as ZSTs for zero cost.

**Moves.** Rust does not guarantee copy elision, and the semantics of `move`
operands are still an open question
([unsafe-code-guidelines #416](https://github.com/rust-lang/unsafe-code-guidelines/issues/416)).
Never assume a big value keeps its address across a move: heap-allocate when
address stability matters. The `memcpy` you see around a move usually means two
simultaneously-live copies or an escaped address, as in the probe above, not the
move itself.

**Alignment rules and packed access.** Alignment is a power of 2; a type's
size is always a multiple of its alignment (the stride rule — it is why
every `array[i]` at offset `i × size_of::<T>()` is validly aligned without
a runtime check: https://doc.rust-lang.org/reference/type-layout.html).
Prefer the byte-array trick (store bytes, `from_ne_bytes` on extract) over
`#[repr(packed)]`: Cloudflare's pingora-ketama packed ring points to 6 bytes
this way and reports 25% less consistent-hashing memory with no unsafe
(vendor-reported; rust-fast-architecture/references/production-case-studies.md).
If you genuinely need `repr(packed)`: `&s.field` on an unaligned field is a
compile error (E0793). Read it with `(&raw const s.field).read_unaligned()` or
`addr_of!(s.field).read_unaligned()` (https://doc.rust-lang.org/nomicon/other-reprs.html).
Verify layouts programmatically: `size_of::<T>()`/`align_of::<T>()` plus
`std::mem::offset_of!(Type, field)` instead of guessing field order;
`-Zprint-type-sizes` on nightly shows the full layout with padding.
For custom allocators, build runtime layouts with
`std::alloc::Layout::from_size_align` (https://doc.rust-lang.org/std/alloc/struct.Layout.html);
the counting-`GlobalAlloc` pattern for measuring per-structure allocation is
in `references/measurement.md`. Canonical reading: the Rustonomicon's data
layout and repr chapters (https://doc.rust-lang.org/nomicon/data.html).

Sources: https://doc.rust-lang.org/reference/type-layout.html ,
https://doc.rust-lang.org/std/option/index.html#representation ,
https://doc.rust-lang.org/nomicon/other-reprs.html ,
https://github.com/rust-lang/rust/pull/112157 ,
https://github.com/rust-lang/rust/blob/master/compiler/rustc_mir_transform/src/cross_crate_inline.rs ,
https://raw.githubusercontent.com/facebook/folly/main/folly/docs/FBVector.md ,
https://users.rust-lang.org/t/when-is-it-morally-correct-to-use-smallvec .

## What "done" looks like

Every optimization that leaves this skill must have all four:

1. **A parity story** — the optimized path agrees with the oracle
   (lengths not divisible by lane counts; float tolerance vs integer
   equality; NaN/edge values). Details: `references/measurement.md`.
2. **A codegen check** — the instructions you promised actually appear in
   the shipping binary (`cargo asm`), not just in a benchmark build. A
   "SIMD" function that calls scalar libm is a common silent failure (e.g.
   `mul_add` on baseline x86_64 calls `fmaf`); if using runtime dispatch,
   check each variant, not just the entry point.
3. **A regression gate** — a CI check so the win survives refactors:
   instruction counts (Gungraun, formerly iai-callgrind; needs Valgrind, so
   Linux CI on Apple Silicon) or median-of-N wall-clock thresholds
   (SpacetimeDB gates the median of 31 runs of each index-scan reducer below
   100 µs), plus a vectorization regression grep over cargo-show-asm output
   (what vectorizes today may not "in a year from now" — Shnatsel; asm is
   the reliable vehicle — remarks print nothing on a default multi-CGU build,
   see `references/codegen-tooling.md`).
4. **An honest number** — the improvement ratio against the recorded
   baseline, on release builds, outside the noise band.

## Reference files

- **references/measurement.md** — criterion hygiene (release-only, cache-
  regime-sized inputs, saved baselines, the false-sharing benchmark's
  lessons: same-session comparisons not absolutes, the straddle hazard,
  verified sums), what criterion's verdicts mean plus the hyperfine and divan
  machinery, benchmark-sink fidelity, the fair-comparison checklist, parity
  tests vs the scalar oracle with a magnitude-aware float tolerance, counting
  allocations, the profiler-metric ranking, per-OS profiling (perf /
  Instruments CPU Counters / mperf / darwin-kperf / Tracy / cachegrind),
  Gungraun instruction counts and gate syntax, CI perf gates (confidence
  intervals not means, variance budgets, rolling-history gates, canaries, the
  rustc-perf fence), microbenchmark→production validation, Little's-law
  validation, the cargo-pgo measurement loop.
- **references/codegen-tooling.md** — cargo-show-asm and cargo-remark
  transcripts and gotchas, `-C remark` delivery and filtering, hand-driving
  rustc gotchas, llvm-mca on macOS (Homebrew keg-only LLVM) and what mca does
  not model, llvm-bolt (Linux-only, Docker route), the PGO/BOLT flag canon
  (Kobzol), the measured LTO→PGO→BOLT ladder with its production caveat, UB
  detection (Miri, sanitizers, loom/shuttle), and superoptimizer status:
  Souper archived, STOKE dormant, egg/egglog/Herbie active, plus the published
  results that set expectations.
- **references/release-flags.md** — release flags per platform: the profile
  fields, the x86_64 baseline decision per OS, measured macOS aarch64 defaults,
  and the WebAssembly pipeline (engine support, load-time failure, JS detection
  with dual builds, wasm-opt flags, engine release cycles).
