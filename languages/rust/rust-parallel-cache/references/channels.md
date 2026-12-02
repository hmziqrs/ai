# Channels, actors, and cross-thread transfer costs

## 1. Channel chooser

Controlling variables in order: **boundedness**, **topology** (SPSC/MPSC/MPMC), **work between sends**, then message size. Numbers below are workload-specific reference points (SPSC vs MPMC, contention profile), not universal rankings; always `black_box` received values in channel benchmarks.

| Regime | Pick | Why |
|---|---|---|
| Bounded tight-loop (any topology) | **crossbeam-channel** or `std::sync_channel` | Lock-free Vyukov array queue (6–9 ns/msg SPSC; crossbeam wins MP cells) |
| Bounded tight-loop | **avoid `kanal`** | Single mutex around `VecDeque`; park/unpark resonates (52–587 ns/msg, 3–90× slower in tight-loop benches) |
| Unbounded SPSC hot path | **kanal** (crossbeam close 2nd) | Cheap uncontended mutex fast path (5.5–36 ns vs crossbeam 9.1) |
| Unbounded MPSC, ≥µs work between sends, ≥24 B | **kanal** over flume/std | Beats flume/std; vs crossbeam is host-dependent |
| Contended MPMC with blocking | avoid `flume` default | Default `Mutex` costs ~2.1–2.2× its `features=["spin"]` build; pick `flume` for sync/async API breadth, not throughput |
| Async Tokio pipeline | `tokio::sync::mpsc` | Cross-thread wakeup tax (~154 ns/msg); sync channels win if receiver is an OS thread |

- **flume `spin` A/B** (bounded `u64`): `mpmc4-tight` 50.1 → 22.8 ns/msg (2.2×); `mpmc4-work` 897.4 → 433.2 ns/msg (2.1×); `spsc-tight` 21.2 → 20.5 ns (unchanged). Do not enable `features=["spin"]` where RTOS/thread priority inversion matters.
- **Async spin-wait collapse**: async channels that spin-wait collapse (15–200×) when all cores are loaded; avoid waker-path allocation and spin policies.

## 2. `Arc` refcount contention & copy threshold

Cloning + dropping a single shared `Arc<u64>` degrades ~17.5× from 1 → 8 threads due to cache-line ping-pong on the 16-byte header (`Rc` single-thread baseline: ~3.1 ns):

| Threads | 1 | 2 | 4 | 8 | 12 |
|---|---|---|---|---|---|
| ns per clone+drop | 3.97 | 9.47 | 23.0 | 67.9 | 69.6 |

- Use `Rc` on single-threaded paths (`clippy::arc_with_non_send_sync`).
- Clone `Arc` on the thread that will drop it; avoid a hot globally-shared `Arc`.
- For inline `Copy` payloads **< ~128 B**, copying beats `Arc` (~35 B/ns `memcpy` vs refcount + malloc).

## 3. Actors & work-stealing queues

| Operation | `actix` | `kameo` | `ractor` |
|---|---|---|---|
| Spawn 10k actors | 5.03 ms | 47.9 ms | 68.5 ms |
| 100k same-thread tell | 9.01 ms (90 ns) | 13.95 ms (140 ns) | 36.83 ms (368 ns) |
| 100k same-thread ask | 212.7 ms (~2.1 µs) | 85.9 ms (~0.86 µs) | 121.7 ms (~1.2 µs) |
| 100k multi-thread ask | 923 ms (~9.2 µs) | 1157 ms (~11.6 µs) | 1171 ms (~11.7 µs) |

- **Actor design rules**: cross-thread `ask` costs ~9–12 µs vs ~0.9–2 µs same-thread (~4–13×). Keep producer and actor on the same runtime/thread when possible; use **bounded** mailboxes (`try_send` + drop/kill for slow sinks; avoid bounded cycles that deadlock). For read-mostly state, prefer sharded `Arc<RwLock<T>>` or MVCC over an actor.
- **`crossbeam-deque`** (`rayon` spine): Chase-Lev deque (`MIN_CAP=64`, `MAX_BATCH=32`, EBR buffer retirement). Steal order: local → batch from global `Injector` → single steal from peers (`Steal::Retry` on CAS race).
- **Async CPU offload**: dispatch CPU work to `rayon` + `tokio::sync::oneshot` — never block Tokio's 512-thread `spawn_blocking` pool with CPU-bound loops, and never `.await` inside rayon.
- **Task scoping**:
  - `JoinSet`: aborts on drop, returns results in completion order; drain with `join_next()` or buffered results can OOM.
  - `TaskTracker`: frees exited tasks immediately (`wait()` after `close()`), does **not** abort on drop.
  - `std::thread::scope` has no stable async equivalent (`moro` `async_scope!` / `task-group` have not released since 2022).

## 4. Zero-copy between threads and processes

- **`Bytes` pipelines**: clone `Bytes` + `split_to`/`slice` views (~5.3 ns/frame vs ~32 ns `to_vec` for 1 KiB, ~6.1×):
```rust
// Frame 1 KiB slices without copying payload bytes:
let frame = buf.split_to(1024); // O(1) refcount bump + pointer advance
```
- **Completion-based buffer passing**: pass owned `Vec`/`BytesMut` to the kernel, receive `(res, buf)`, `freeze()`/`split_to()` into parsers.
- **Zero-copy deserialization (`rkyv`)**: unvalidated access is ~1.25 ns vs ~367 µs validated upfront on `log` (~1.6 ms to deserialize). Budget validation for untrusted input.
- **Shared memory (`memmap2`)**: uses `MAP_SHARED` with **no synchronization**. Channels cannot cross processes; use Unix sockets for control plane and seqlocks/atomics or single-writer handoff over `MAP_SHARED` for data plane.
