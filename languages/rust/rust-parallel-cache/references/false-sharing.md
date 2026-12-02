# False sharing — padding, pitfalls, and detection

## Rules & measured ratio

- **Never let two independently-written hot objects share a cache line.**
- **Penalty**: **~7–18×** across six sessions on Apple M3 Max (4 threads × 20M `fetch_add` each). Never rely on absolute ns/op across runs; compare before/after **interleaved in the same session**.
- **64 B vs 128 B**: `#[repr(align(64))]` removed ~87–98% of the penalty on M3 Max, but `#[repr(align(128))]` / `CachePadded` was consistently at least as fast and often ~20–25% faster. Use **128 B / `CachePadded`** as the portable default:
  - Covers 128 B lines on Apple Silicon / big.LITTLE ARM64.
  - Covers Intel's spatial prefetcher (pulls adjacent 64 B line pairs).
  - `CachePadded` pads to 128 B on x86_64/aarch64/ppc64, 256 B on s390x, 64 B elsewhere.

## Ordering is not a lever

For contended `fetch_add`, the cache line still has to bounce between cores:
- **x86_64**: `Relaxed`, `AcqRel`, and `SeqCst` all emit identical `lock xadd`.
- **aarch64 (LSE)**: `ldadd` (`Relaxed`) vs `ldaddal` (`AcqRel`/`SeqCst`) differs only ~2–10% vs a ~7–18× layout penalty.

Fix layout first; memory ordering only matters for plain loads/stores.

## Benchmark-harness pitfalls

1. **Straddle hazard**: an unaligned packed array `[AtomicU64; 4]` can straddle a cache-line boundary, understating contention ~2–4×. Force `#[repr(align(128))]` on the bad baseline too.
2. **Verify sums**: read counters back after `join()` and assert the total (`80_000_000` for 4×20M) so dead-store elimination or broken indexing cannot hide.
3. **Interleaved best-of-3**: run variants interleaved on a quiet machine; take the minimum per layout.

## Kernel-doc layout rules

- Separate hot globals into dedicated cache lines.
- Group fields written *together* on the same line; separate read-mostly fields from write-heavy fields.
- Prefer per-thread / per-shard counters combined at read time over a single shared atomic.

## Detection: `perf c2c` (Linux) & macOS

```sh
perf c2c record -- ./bench
perf c2c report --stdio        # HITM (hit-modified) per Source:Line
perf c2c record --double-cl -- ./bench   # catch adjacent-line prefetch effects
```

| Vendor | Default `perf c2c` events | Notes |
|---|---|---|
| Intel | `cpu/mem-loads,ldlat=30/P` + `cpu/mem-stores/P` | Requires PEBS |
| AMD | `ibs_op//` or `ibs_op/ldlat=30/` | IBS Op; **not supported on Zen 3** |
| Arm64 | `arm_spe_0/ts_enable=1,pa_enable=1,load_filter=1,store_filter=1,min_latency=30/` | SPE; defaults to peer mode |

Pair with `pahole` to inspect struct offsets. On macOS (no `perf c2c`), detect empirically: if padding hot fields changes throughput >2×, you had false sharing.

## Fix pattern

```rust
use crossbeam_utils::CachePadded;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::Arc;
use std::thread;

#[derive(Default)]
struct Counters {
    c0: CachePadded<AtomicU64>,
    c1: CachePadded<AtomicU64>,
    c2: CachePadded<AtomicU64>,
    c3: CachePadded<AtomicU64>,
}

fn run() {
    let s = Arc::new(Counters::default());
    let handles: Vec<_> = (0..4u64).map(|i| {
        let s = s.clone();
        thread::spawn(move || {
            let c = match i { 0 => &s.c0, 1 => &s.c1, 2 => &s.c2, _ => &s.c3 };
            for _ in 0..20_000_000 { c.fetch_add(1, Ordering::Relaxed); }
        })
    }).collect();
    for h in handles { h.join().unwrap(); }
    let sum: u64 = [&s.c0, &s.c1, &s.c2, &s.c3].iter().map(|c| c.load(Ordering::Relaxed)).sum();
    assert_eq!(sum, 80_000_000);
}
```
