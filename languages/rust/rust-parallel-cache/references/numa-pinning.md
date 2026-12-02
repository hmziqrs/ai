# Thread pinning and NUMA memory binding

## `core_affinity::set_for_current` per OS

| OS | Underlying call | Behavior |
|---|---|---|
| Linux / Android | `sched_setaffinity(2)` (pid 0) | Real per-thread pinning; takes effect immediately |
| Windows | `SetThreadAffinityMask` | Real per-thread pinning |
| macOS | `thread_policy_set(THREAD_AFFINITY_POLICY)` | Hint only; on Apple Silicon returns `false` (`KERN_NOT_SUPPORTED` 46). Use QoS instead |

`core_affinity::get_core_ids()` is topology-blind (`0..n`); combine with `hwlocality` or sysfs when clusters/CCXs/SMT matter.

## Verified `rayon` pinning pattern

```rust
use rayon::ThreadPoolBuilder;

let cores = core_affinity::get_core_ids().expect("core ids");
let pool = ThreadPoolBuilder::new()
    .num_threads(cores.len()) // explicit so idx always fits `cores`
    .start_handler(move |idx| {
        core_affinity::set_for_current(cores[idx]); // ignore false on macOS
        // Perform NUMA first-touch allocation / QoS setup here
    })
    .exit_handler(|_idx| { /* cleanup */ })
    .build()
    .unwrap();
```

- `spawn_handler(|thread| ...)` is safe (`rayon-core` 1.13+) for custom thread names/stack sizes; prefer `start_handler` otherwise.

## Linux CLI & NUMA policy semantics

```sh
taskset -c 0-3 ./bench                     # pin process to CPUs 0–3
numactl --physcpubind=0-3 ./svc            # CPU binding, NUMA-aware
numactl --cpunodebind=0 --membind=0 ./svc  # CPU + memory node binding
numactl --interleave=all ./stream          # round-robin pages across nodes
```

- **First-touch default (`MPOL_LOCAL`)**: Linux allocates a page on the node of the CPU that **first writes** it. Always allocate and initialize per-worker data inside the owning worker (`start_handler`).
- `mbind(2)` affects only new pages unless `MPOL_MF_MOVE` (or `MPOL_MF_MOVE_ALL` with `CAP_SYS_NICE`) is passed. `MAP_SHARED` ignores `mbind` and follows the allocating thread's policy.
- `MPOL_INTERLEAVE`: use only for pure-bandwidth streaming (~1 MB+ regions with uniform access).
- Inspect per-node hits/misses: `/sys/devices/system/node/node*/numastat`.

## Rust memory-binding APIs

1. **`hwlocality`** (maintained `hwloc` binding): provides `bind_memory`, `allocate_bound_memory`, `bind_memory_area`, and `MemoryBindingPolicy::{FirstTouch, Bind, Interleave}`. **Avoid `hwloc2`** (stale since 2020, no memory-binding API). **Watch name collision**: crates.io `numa` is a DNS resolver, not libnuma.
2. **Raw `libc::syscall(libc::SYS_mbind, ...)`**: `libc` exposes `SYS_mbind`/`SYS_set_mempolicy` and `MPOL_*` constants, but not `MPOL_MF_*` flags (define from `<linux/mempolicy.h>`):

```rust
let rc = unsafe {
    libc::syscall(
        libc::SYS_mbind, addr, len, libc::MPOL_BIND as i32,
        nodemask_ptr, maxnode, 0, // flags e.g. MPOL_MF_MOVE
    ) as i32
};
```

## Transparent huge pages (THP) & tail latency

- **Recommended pattern**: set system THP to `madvise` and call `madvise(..., MADV_HUGEPAGE)` on per-core arenas before pre-faulting — gets TLB coverage without global compaction stalls.
- **Fork/COW hazard (Redis)**: disabling THP is critical for services that `fork()`/snapshot, because a copy-on-write fault copies 2 MiB instead of 4 KiB.

## Pinned NUMA-local pool checklist

1. Query real cache/NUMA domains (`topology.md`).
2. Reserve cores for OS/IRQ on dedicated hosts.
3. Pin workers in `start_handler` (Linux) or set QoS (Apple Silicon).
4. Allocate and first-write each worker's working set inside the worker.
5. Verify with `numastat` (Linux) or per-cluster timing (macOS).
