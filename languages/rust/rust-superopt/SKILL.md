---
name: rust-superopt
description: Triage and benchmark-first entry point for Rust optimization. Owns release profiles, measurement/CI gates, PGO/BOLT, sorting, and layout/container choices; routes SIMD, parallelism, architecture, strings, succinct sets, wire stack, and storage to sub-skills.
---

# Rust Super-Optimization — Triage, Measurement, Routing

Router for "make it faster" requests and owner of trustworthy baselines, release-profile hygiene, and whole-binary codegen. Work in order:
1. **Release hygiene** (Step 0) — never benchmark debug or misconfigured builds.
2. **Benchmark baseline + target** (Step 1) — keep the scalar oracle forever; stop once target is met.
3. **Triage bucket** (Step 2) — compute, memory, lock, or IO (Amdahl caps everything).
4. **Climb the lever ladder / route** (Steps 3–4) — or apply PGO/BOLT directly.

## Step 0 — Release-profile hygiene
- Cargo defaults release to `opt-level = 3`. Compare 2 and 3 for hot loops. Size level `"z"` disables loop autovectorization, while explicit SIMD and fixed-size copies can still emit vector instructions and small functions can still inline. Inspect the optimized code for the actual target and toolchain.
- SIMD-heavy crates (e.g. `zune-jpeg`) crawl in dev/test builds: set `opt-level = 3` per package in `[profile.dev.package.<name>]` if benchmarking through them.
- Use the shipping profile for production-shaped measurements. For a diagnostic that removes cross-crate LTO and local ThinLTO, create a separate profile with `lto = "off"`. `lto = false` still permits local ThinLTO across codegen units. Check actual inlining or call boundaries in assembly, since ordinary cross-crate inlining can still happen.

```toml
[profile.inspect]
inherits = "release"
lto = "off"
strip = "none"
```
- `-C target-cpu=native` is **non-distributable** (crashes on older CPUs). Shippable middle ground: `-C target-cpu=x86-64-v2/v3/v4` when fleet floor allows (`references/release-flags.md`).
- Put CPU-specific flags in the matching target table in `.cargo/config.toml`. Cargo's precedence is `CARGO_ENCODED_RUSTFLAGS`, then `RUSTFLAGS`, then the combined matching target triple and `cfg` entries, then `build.rustflags`. If a PGO wrapper supplies an environment value, check `cargo -vv` to confirm the CPU floor reaches `rustc`:

```toml
[target.x86_64-unknown-linux-gnu]
rustflags = ["-C", "target-cpu=x86-64-v3"] # only if fleet supports AVX2
```

## Step 1 — Benchmark before touching code
- Write a `criterion` benchmark and keep the scalar path as the parity oracle (`references/measurement.md`).
- Put library benchmarks in a **separate workspace member** (`members = ["benchmarks"]`): in-crate benches overstate library speed via intra-crate inlining.
- Save and compare baselines (`cargo bench -- --save-baseline main`, then `--baseline main`). Treat criterion's ~±1% noise band as a starting threshold; verify significance against your runner's actual variance.
- **Cold-state & small-N**: hot microbenchmarks miss i-cache/branch-predictor coldness; `95+%` of real `slice::sort` calls have `len <= 20`. Use `std::hint::black_box` on inputs and verify a sanity sum.
- **Variance & CI gates**: buy runner variance (`CoV < 5%`) before trusting gates; gate on CIs or rolling history (`>= 4σ`), or use deterministic instruction counts (`gungraun` on Linux CI). Never trust `llvm-mca` alone — read asm and measure.
- For causal comparison, keep target CPU, lockfile, toolchain, link inputs, stripping and debug metadata the same when varying LTO or optimization level. Build each arm into a separate target directory and interleave runs on identical input distributions. If shipping strip differs, build that exact profile for deployment verification and report its artifact size separately.

## Step 2 — Triage: compute vs memory vs lock vs IO
| Evidence | Bucket | Route to |
|---|---|---|
| Hot loop, high IPC, scales with threads | **Compute** | `rust-simd-crates` (crate swap) or `rust-simd-kernels` (autovec / SIMD) |
| Time/elem grows with size; collapses past L2; high `cache-misses` | **Memory** | `rust-parallel-cache` (layout/blocking); huge int sets → `rust-succinct-structures`; strings → `rust-string-perf` |
| Threads idle; stops scaling; `Mutex`/atomics/wait | **Lock** | `rust-fast-architecture` (sharding, single-writer); false sharing → `rust-parallel-cache` |
| Syscalls, network, fsync dominate; CPU idle | **IO** | `rust-fast-architecture` (group commit); wire/HTTP/gRPC → `rust-service-comms`; disk → `rust-embedded-storage` |

Profiling quickstart (details in `references/measurement.md`):
- **Linux**: `perf stat -e cache-references,cache-misses`, `perf mem`, `perf c2c` (false sharing).
- **macOS**: `xcrun xctrace record --template 'CPU Counters'` (Apple Silicon), `mperf` / `darwin-kperf`. (No Valgrind arm64 port.)
- **Cross-OS**: Tracy for span timelines; `valgrind --tool=cachegrind --cache-sim=yes` on Linux/Intel.

## Step 3 — The lever ladder (cheapest first; stop at target)
1. **Swap an accelerated crate** (`memchr`, `simd-json`, `blake3`, `flate2`+`zlib-rs`, `crc32fast`, `httparse`) → `rust-simd-crates`.
2. **Fix autovectorization** (`chunks_exact` / `slice::as_chunks`, `algebraic_add` for float reductions) → `rust-simd-kernels`.
3. **Cut allocations & shrink types** — DHAT/`dhat-rs`, `with_capacity`, `clone_from`, `Cow`, reuse buffers, keep hot by-value types small (e.g., `<= 128 B` starting heuristic) → **stay here** (strings → `rust-string-perf`, compact int sets → `rust-succinct-structures`).
4. **Parallelize** (`rayon::par_iter`) → `rust-parallel-cache`.
5. **Cache & affinity** (`CachePadded` / 128 B alignment, blocking, pinning, NUMA) → `rust-parallel-cache`.
6. **Hand-written SIMD** (`pulp`/`fearless_simd`/`wide` → intrinsics + runtime dispatch) → `rust-simd-kernels`.
7. **Architecture / storage / wire** → `rust-fast-architecture`, `rust-embedded-storage`, `rust-service-comms`.

Whole-binary levers owned here (`references/codegen-tooling.md`):
- **PGO**: `cargo pgo build` → run representative workload → `cargo pgo optimize` (needs `rustup component add llvm-tools`).
- **BOLT**: ~2–5% on top of PGO; requires `-C link-args=-Wl,-q` and **Linux only** (use Docker/Linux CI from macOS).

## Step 4 — Routing table
| User asks about | Route to |
|---|---|
| Crate swaps (`simd-json`, `memchr`, `zlib-rs`, which SIMD crate) | `rust-simd-crates` |
| Vectorization diagnosis, `core::arch`, `wide`/`pulp`/`fearless_simd`, GPU offload | `rust-simd-kernels` |
| `rayon`, false sharing, NUMA, thread pinning, QoS/E-cores, allocators | `rust-parallel-cache` |
| Thread-per-core, sharding, single-writer, group commit, async runtime choice | `rust-fast-architecture` |
| Roaring bitmaps, rank/select, Elias-Fano, MPHF, ART | `rust-succinct-structures` |
| `String` vs `Box<str>` vs `Arc<str>`, SSO, interning, `to_lowercase` | `rust-string-perf` |
| `hyper`, HTTP/2, `tonic`, `reqwest` vs `ureq`, wire formats | `rust-service-comms` |
| `fjall` vs `redb` vs LMDB vs SQLite, LSM tuning, `fsync`, `mmap` | `rust-embedded-storage` |
| Sorting, struct layout/niches, `Copy` vs `Clone`, `dyn`, containers, PGO/BOLT | **stay here** |

### Sorting quick rules (Rust >= 1.81)
- `slice::sort` (driftsort) and `slice::sort_unstable` (ipnsort) are adaptive (`O(N log K)`). Don't hand-roll comparison sorts; comparators violating total order may panic.
- `95+%` of calls have `len <= 20` (inlined insertion sort). Top-k → `select_nth_unstable*`. Large scalar keys → `radsort`. Tiny binary size → `tiny-sort`.

### Types, indirection, and containers
- **Layout**: `repr(Rust)` reorders fields to kill padding (`{u8, u64, u8}` = 16 B vs 24 B `repr(C)`). Flatten nested hot structs; use `repr(C)` only at FFI. Verify with `size_of`, `offset_of!`, or `RUSTFLAGS="-Zprint-type-sizes" cargo +nightly build`.
- **Niches**: `Option<T>` is same-size as `T` for `&T`, `&mut T`, `Box`, `NonNull`, `NonZero*`, fn pointers, and transparent wrappers. Raw pointers (`*const u8`) have **no** niche (`Option<*const u8>` = 16 B). `#[repr(u8)]`/`repr(C)` on fieldful enums kills niche packing.
- **Copy/Clone & memcpy**: derived `Clone` lowers like `Copy` after inlining. Above LLVM's per-target cutoff, copies become `memcpy` (starting heuristics—verify with `cargo asm`/benchmarks on target CPU and `rustc`/LLVM version): **~128 B on x86_64, ~256 B on aarch64, ~64 B on riscv64gc** (`opt-level=3`; ~16 B for `[u8; N]` on riscv64gc). Keep hot by-value types small (`<= 128 B` heuristic).
- **Generics vs `dyn`**: indirect call itself is ~free; the cost is blocking inlining/constant folding. Monomorphizing 200× bloats `.text` ~10×; split a thin generic wrapper over a non-generic inner fn (`std::fs::read` pattern). Audit with `cargo llvm-lines`.
- **Indirection**: raw copy < `Rc` < `Arc` << `malloc+free`. Inline `[u8; N]` copy beats `Arc` clone+drop up to ~128–256 B (starting heuristic—benchmark on target CPU/allocator); heap `Vec` clone never beats `Arc<[u8]>`. Contended `Arc` collapses ~17× — clone only where dropped. Avoid `Arc<Vec<u8>>`; use `Box<[u8]>`, `Arc<[u8]>`, or `Bytes`. Exact-fit `SmallVec` beats growing `Vec`, spilled `SmallVec` is worse; known max → `ArrayVec`.
- **Containers**:
  - `Vec` doubles capacity (use `with_capacity`! 1M blind pushes = 19 allocs vs 1).
  - Read-many map: sorted `Vec` + `binary_search` beats `BTreeMap` at all warm lookup sizes (crossover is mutation).
  - `IndexMap` vs `HashMap`: ~1.7× slower lookup, ~7.8× faster iteration, +20% RAM.
  - Never `Vec::insert(0)` in a loop (use `VecDeque::push_front` or push + `reverse()`).
  - SoA (`Vec<Field>` vs `Vec<Struct>`) is a starting heuristic that tends to win on selective-field scans of wide elements (`>= 240 B`, parity ~16–24 B)—verify with benchmarks.
- **ZSTs & moves**: `Vec<ZST>` never allocates (capacity = `usize::MAX`); encode state/proofs as ZSTs. Never assume big values keep their stack address across a move; heap-allocate when address stability matters.
- **Packed access**: prefer `[u8; N]` + `from_ne_bytes` over `#[repr(packed)]`; if packed, read with `(&raw const s.field).read_unaligned()` (`&s.field` is E0793).

## Whole-binary PGO & BOLT quickstart
```sh
# PGO (needs: rustup component add llvm-tools)
cargo pgo build
./target/<host-triple>/release/<bin>   # run representative workload
cargo pgo optimize
```
- **BOLT** (Linux ELF only; use Docker/Linux CI from macOS): adds ~2–5% on top of PGO. Link with `RUSTFLAGS="-C link-args=-Wl,-q"` (`cargo pgo bolt build --with-pgo` → run → `cargo pgo bolt optimize --with-pgo`). Always validate gains against production telemetry.

## What "done" looks like
1. **Parity**: optimized path matches scalar oracle (tail lengths, float tolerance, NaN/edge cases).
2. **Codegen**: `cargo asm` confirms promised instructions in the shipping binary (not libm `fmaf` fallback).
3. **Regression gate**: `gungraun` instruction counts, median-of-N latency gate, or `cargo asm` grep in CI.
4. **Honest delta**: release-build ratio vs saved baseline, outside noise band, validated in production telemetry.

## Reference files
- `references/measurement.md` — criterion/divan/hyperfine, parity tolerance, allocation counting, per-OS profilers, gungraun & CI gates.
- `references/codegen-tooling.md` — `cargo-show-asm`, `-C remark` caveats, `llvm-mca`, PGO/BOLT recipes, Miri/sanitizers.
- `references/release-flags.md` — release profile fields, x86_64 baselines, macOS aarch64 defaults, WebAssembly SIMD pipeline.
