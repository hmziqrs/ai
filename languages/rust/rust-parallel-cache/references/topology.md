# CPU topology and cache hierarchy

Size shards and tiles from real cache domains — never assume a flat "L3".

## Apple Silicon (M3 Max)

```sh
sysctl -a | grep -Ei 'perflevel|cachelinesize'
```

| Key | Value | Meaning |
|---|---|---|
| `hw.ncpu` / `hw.physicalcpu` | 16 / 16 | No SMT |
| `hw.perflevel0.*` (Performance) | 12 cores, 192 KiB L1i, 128 KiB L1d | **16 MiB L2 shared per 6 P-cores** (`cpusperl2 = 6` → **two 6-core clusters**) |
| `hw.perflevel1.*` (Efficiency) | 4 cores, 128 KiB L1i, 64 KiB L1d | **4 MiB L2 shared by all 4 E-cores** |
| `hw.cachelinesize` | 128 B | Both core types |

- **Cluster rule**: a 12-shard P-pool spans two private 16 MiB L2 domains; size shards per **6-core cluster**, not per chip.
- **Legacy-key trap**: `hw.l1dcachesize` (64 KiB) and `hw.l2cachesize` (4 MiB) mirror the **E-core** values. Always read `hw.perflevelN.*`.

## x86 servers (64 B cache lines)

| CPU | L1d / L1i | L2 | L3 / LLC | Topology shape |
|---|---|---|---|---|
| AMD Zen 4 (Genoa) | 32 / 32 KiB | 1 MiB/core | 32 MiB per **8-core CCX** | Cross-CCX = cross-die latency; SMT2 siblings share L1/L2 |
| Intel Sapphire Rapids | 48 / 32 KiB | 2 MiB/core | ≤112.5 MiB (~1.875 MiB/core) | **Unified mesh LLC** (use **SNC** for domain boundaries) |
| Intel Granite Rapids | 48 / 64 KiB | 2 MiB/core | ~3–3.9 MiB/core (up to 504 MB) | Unified mesh LLC |

- Keep AMD shards inside one 32 MiB CCX; on Intel mesh CPUs, detect sub-NUMA clustering (SNC) via sysfs/`lscpu` and bind with `numactl`.

## Querying topology

- **macOS**: `sysctl hw.perflevelN.*`.
- **Linux**:
  - `lscpu -C` (caches), `lscpu -e` (per-CPU), `numactl --hardware` (NUMA nodes).
  - `/sys/devices/system/cpu/cpuX/cache/indexY/{level,type,size,coherency_line_size,shared_cpu_list}` — `shared_cpu_list` tells you which CPUs share each cache.
  - `/sys/devices/system/cpu/cpuX/topology/thread_siblings_list` (SMT siblings).
  - `sched_getcpu()` (vDSO) for NUMA-local checks in first-touch paths.

## Topology & affinity crates

| Crate | Use when | Notes |
|---|---|---|
| `hwlocality` | Full CPU + memory topology & binding | Maintained `hwloc` binding (`bind_memory`, `MemoryBindingPolicy`) |
| `hwloc2` | **Avoid** | Stale since 2020; no memory binding |
| `core_affinity` | Plain Linux/Windows pinning | Topology-blind (`0..n` on macOS; returns `false` on Apple Silicon) |
| `raw-cpuid` | x86 CPUID leaf 4 cache params | x86 only |
| `gdt-cpus` | Hybrid P/E topology (`hw.perflevelN`) | Skip pin failure gracefully on Apple Silicon |
| `qos-threads` | RAII QoS (`with_qos`) | Restores prior class on drop/panic (macOS/Linux/Android) |
| `eco-mode` | Low-priority background | Uses `PRIO_DARWIN_BG` via `setpriority`, not QoS |
| `darwin-kperf` | macOS PMU counters | Experimental bindings to private kperf frameworks |

## Sizing rules

1. Shard per **cache domain** (`shared_cpu_list` / `cpusperl2`: 6-core cluster on M3 Max, 8-core CCX on Zen 4, SNC node on Intel), not per socket.
2. Replicate shared structures across domains and combine at the end when cross-domain traffic dominates.
3. Keep per-shard working set inside the domain's shared cache minus streaming input.
4. On SMT systems, pin to physical cores first; use both siblings only when throughput outweighs per-thread latency.
