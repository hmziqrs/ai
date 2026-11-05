# Channels, actors, and cross-thread transfer costs

Which channel crate by regime, what the refcount and wakeup taxes actually cost, and
how to move buffers between threads without copying. Provenance: **[local]** =
measured on Apple M3 Max (12 P-cores, rustc 1.98.1); **[3p]** = independent third
party; **[vendor]/[author]** = vendor- or author-reported; **[source]** = verified by
reading crate source at the versions in `concurrent-maps-lockfree.md` § 7 or named in
place. Channel timings are single-run or best-of-3, so treat them as directional
orderings. The stable findings are the *rankings within one regime*, re-confirmed
across sessions.

## 1. The channel chooser

The controlling variables, in order: **boundedness** (does backpressure act?),
**topology** (SPSC vs MPSC vs MPMC), **work between sends** (tight loop vs µs-scale
compute), and only then message size. Message size alone never flipped
crossbeam↔kanal in tight loops.

| Regime | Pick | Measured why [local] |
|---|---|---|
| Bounded tight-loop, any topology | **crossbeam-channel** or std `sync_channel` | SPSC u64: crossbeam 6.4, std 5.7 ns/msg; crossbeam won every 4P1C/4P4C cell (20–121 ns across sizes) |
| Bounded tight-loop | **never kanal** | 52–587 ns/msg, unstable (park/unpark rhythm resonates with scheduler state); 3–90× behind crossbeam, and slowest in every bounded cell of a rustc 1.99.1 re-run |
| Unbounded SPSC hot path | **kanal** (crossbeam close 2nd) | kanal 5.5–36 ns vs crossbeam 9.1; flume 18.0; std 9.8 |
| Many producers, real work between sends (≥µs), unbounded, ≥24-B messages | **kanal** over flume/std; vs crossbeam host-dependent | forum bench: kanal 3.0×/2.7× ahead of crossbeam at 24/256 B [3p]; 4-producer replica: crossbeam 167.5 vs kanal 199.9 ns [local] |
| Contended MPMC with blocking | avoid flume default | flume 897 ns/msg work-mode vs crossbeam 166 [local]; `features=["spin"]` halves flume but still trails |
| Async tokio pipeline | tokio::sync::mpsc | 154 ns/msg (4P1C u64), the cross-thread wakeup tax; sync channels beat it when the receiver can be a thread |

Mechanisms behind the table [source]: **kanal 0.1.1 is one custom mutex around a
`VecDeque`** with a parking waitlist (`ChannelInternal` in `src/internal.rs`), cheap
when uncontended and never full, pathological in lock-step bounded transfer.
**crossbeam bounded** is a lock-free array queue with per-slot sequence, based on
Vyukov's bounded MPMC queue (stable 6–9 ns [local]). **flume** is a single-lock design
(below).

Bench hygiene from the source thread: **`black_box` the received value**. Adding it to
the forum's bench made "quite a big difference and levelled the playing field a fair
bit": crossbeam and std went to near-identical results and kanal's lead on integers
disappeared.
https://users.rust-lang.org/t/simple-and-fast-channel-too-good-to-be-true/104036

## 2. flume: the default lock vs the `spin` feature

flume keeps the entire channel state (`sending`, `queue: VecDeque<T>`, `waiting`) behind
one `ChanLock`, with no `unsafe` code in the crate [source, flume 0.12.0]. `ChanLock` is
a std `Mutex` by default and a spinlock only with `features=["spin"]`. That choice
predates 0.11: flume 0.10.14 has the same `Chan` struct and the same cfg [source]. What
0.11.0 (2023-08-16) changed, through PR #130 (motivated by RTOS priority inversion,
merged the same day, no benchmark in the PR), was the remaining spinlock in the `Hook`
slot. Local A/B, flume 0.12.0 with vs without `features=["spin"]` [local]:

| cell | default | with `spin` |
|---|---|---|
| mpmc4-tight bounded u64 | 50.1 ns/msg | **22.8** (2.2×) |
| mpmc4-work bounded u64 | 897.4 ns/msg | **433.2** (2.1×) |
| spsc-tight bounded u64 | 21.2 | 20.5 (unchanged) |

So the `spin` feature halves contended MPMC cost and leaves SPSC alone. That A/B
compares two builds of one version. A single re-run on rustc 1.99.1, with the machine busy,
agreed on contended MPMC (105 → 37 ns/msg) and was too noisy to settle SPSC: crossbeam's
own bounded SPSC cell moved 4× between the two builds. The same run showed no consistent
gap between 0.10.14 and 0.12.0 (4P4C bounded 156 vs 105 ns/msg, bounded SPSC 107 vs 206,
unbounded about equal), so it gives no evidence that 0.11 regressed. Do not turn `spin` on
where priority inversion matters, which is why it became opt-in.

Third-party corroboration is mixed: in the 2023 forum bench, after the `black_box` fix,
flume trailed crossbeam 3.2× on integers but tied it at 24 and 256 B. The maintainer's
acknowledgment is generic: #162 (2025-03) says std's move to crossbeam internally
"silently improved the performance of a lot of programs", and #105 (2022, still open)
says crossbeam's design "has the edge in very high contention scenarios". The README's
"Always faster than `std::sync::mpsc`" bullet sits above a benchmark graph last updated
in 2021, before std adopted crossbeam in Rust 1.67, and measured false locally on all
12 head-to-head cells [local]. flume's changelog puts it in casual maintenance mode
since 0.11.1. Decision: flume for API breadth (sync/async mixing, select), not
throughput.
https://github.com/zesterer/flume/pull/130 ,
https://github.com/zesterer/flume/issues/162 ,
https://github.com/zesterer/flume/issues/105

## 3. kanal's regimes and war stories

- kanal's README benchmark table is **image-only**. Its harness
  (https://github.com/fereidani/rust-channel-benchmarks) is documented in text: 1M
  messages, 4 threads; the README's current image is from a Ryzen 9 9950X, rustc 1.85.1,
  March 2025. The harness README explains why async can beat sync in these runs: Tokio
  switches to the next coroutine on the same thread when a message is ready, which is
  much cheaper than communicating across threads. Sync regains the lead as buffer size
  grows.
- **kanal async collapse (issue #12, 2022)**: bounded async channels of size 0 or 1 ran
  ~15× to over 200× slower than sync when another process loaded all cores on a large
  cloud host. The maintainer's fix uses Tokio context switching without spin-waiting or
  heap allocation, and the reporter then saw async ahead of sync. Transferable rule:
  **async channels that spin-wait collapse under CPU load**; waker-path allocation and
  spin policy are the failure modes.
  https://github.com/fereidani/kanal/issues/12
- The forum's kanal-vs-crossbeam 3× magnitude did not reproduce in a 4-producer replica
  [local], so quote it as one host's regime, not a law.

## 4. Arc refcount contention (the Send/Sync runtime tax)

Clone+drop on a single shared `Arc<u64>`, barrier-synchronized threads [local; a second
session measured the same shape at 3.77/9.50/19.59/66.11 ns for 1/2/4/8 threads, 265 M
ops/s collapsing to 15 M, ~17.5×]:

| threads | ns per clone+drop |
|---|---|
| 1 | 3.97 |
| 2 | 9.47 |
| 4 | 23.0 |
| 8 | 67.9 |
| 12 | 69.6 |

`Rc` is 3.09 ns (the same benchmark's single-thread row). The cost is cache-line
ping-pong on the 16-B header, not the atomic instruction (Apple Silicon LSE atomics; x86
`lock`-prefixed RMWs were not re-verified here). Rules: clone an Arc where it will be
dropped; a hot widely-shared refcount is a contention point; `Rc` over `Arc` on
single-threaded paths (clippy's `arc_with_non_send_sync` suggests this when the payload
is not `Send + Sync` [local]). For an inline payload, an uncontended copy beats an Arc
below ~128 B (≈35 B/ns memcpy vs a 3.8-ns refcount pair + `Arc::new`'s ~14–19-ns malloc)
[local]; a payload that owns heap memory also pays its own allocations.

## 5. Actors: what a message costs

Third-party measurements (https://github.com/xuchaoqian/rust-actors-benches; 3.1 GHz
quad-core i7, macOS 13.6.5, Rust 1.84.0; Actix 0.13.5, Kameo 0.14.0, Ractor 0.14.6, the
latter two now at 0.22.2 and 0.16.5) [3p]:

| operation | actix | kameo | ractor |
|---|---|---|---|
| spawn 10k actors | **5.03 ms** | 47.9 ms | 68.5 ms |
| 100k same-thread tell | **9.01 ms (90 ns/msg)** | 13.95 (140 ns) | 36.83 (368 ns) |
| 100k multi-thread tell | 28.9 ms | **27.5 ms** | 34.5 ms |
| 100k same-thread ask/call | 212.7 ms (~2.1 µs) | **85.9** (~0.86 µs) | 121.7 (~1.2 µs) |
| 100k multi-thread ask/call | **923 ms (~9.2 µs)** | 1157 (~11.6 µs) | 1171 (~11.7 µs) |

The load-bearing comparison: **a cross-thread ask costs ~9–12 µs against ~0.9–2 µs for
the same ask on one thread (~4–13×)**, and a same-thread tell is 90–370 ns. The hop, not
the mailbox, dominates. Design rules: keep producer and actor on the same runtime
context when you can; use bounded mailboxes or you have no backpressure (actix, kameo and
xtra offer them; ractor 0.16.5's mailbox is unbounded [source]); for read-mostly state
consider sharded `Arc<RwLock<T>>` or MVCC instead of an actor. actix runs on its own
single-threaded arbiters. xtra's README claims under 170 ns from send to processed, for
sends that do not wait for a result [author]. The no-framework baseline (Alice Ryhl):
task owning state + `mpsc::Sender` handle + enum messages + `oneshot` replies + bounded
channels (avoid cycles of bounded channels, which can deadlock; `try_send` and killing
the actor suits overloaded sinks such as a slow connection).
https://ryhl.io/blog/actors-with-tokio/

## 6. crossbeam-deque (rayon's spine) [source]

Chase & Lev dynamic work-stealing deque (SPAA 2005, cited in `deque.rs`); `MIN_CAP = 64`,
`MAX_BATCH = 32` (steal-batch cap), power-of-two buffers, `AtomicU64` indices where
available, buffers retired via crossbeam-epoch. The crate's documented steal order: local
queue → batch from the global injector (`steal_batch_and_pop`) → single steal from each
stealer, retrying on `Steal::Retry` (CAS races are expected, not errors). rayon-core 1.13.0
depends on it. rayon defaults to `available_parallelism()` threads unless
`RAYON_NUM_THREADS` is set, while tokio's blocking pool caps at 512, so never park
CPU-bound work on the 512-thread pool. For CPU work from async, use rayon +
`tokio::sync::oneshot` [local: compiled and run] and never `.await` inside rayon callbacks
(parallel iterators are blocking).

Scope/group rules: **JoinSet** = abort-on-drop [local] + completion-order results; a
never-`join_next`ed JoinSet **accumulates results and can OOM**. Use TaskTracker when
exited tasks must free memory, need keep-alive (`wait` until `close()` + empty), or shared
spawning; TaskTracker does NOT abort on drop [local]. `std::thread::scope` has no stable
async equivalent; moro (0.4.0, `async_scope!`, borrowed data, self-described experiment;
compiled and run on rustc 1.99.1 [local]) and task-group (0.2.2, 2022) are the candidates,
and neither has released since 2022.

## 7. Zero-copy between threads and processes

- **`Bytes` pipelines**: hand `Bytes` clones + `split_to`/`slice` views to every stage, so
  per-stage cost is a refcount bump (§4 economics) + view arithmetic. Framing 1-KiB frames
  via `Bytes::split_to` measured **5.26 ns/frame vs 32.32 for `to_vec()`** (6.1×) [local].
- **Buffer-passing reads** are the end-to-end pattern (tokio-uring README,
  https://github.com/tokio-rs/tokio-uring): the buffer goes to the kernel by ownership and
  comes back when the operation completes, as in
  `let (res, buf) = file.read_at(buf, 0).await;` (Linux only, not compiled here). Allocate
  once, kernel fills, `freeze()`/`split_to` into the parser: recv→frame→handler ≈ refcount
  + pointer math. Bytes crate mechanics and the hyper/tonic pipelines live in
  `rust-service-comms` (§ Zero-copy buffer discipline).
- **Serialization across the boundary**: rkyv on the `log` dataset [3p, rkyv 0.8.18, table
  updated 2026-10-05, https://github.com/djkoloski/rust_serialization_benchmark]: access
  1.25 ns unvalidated or 367 µs validated upfront, vs 1.56–1.92 ms to deserialize and own.
  If input can be untrusted, budget the validation, not the nanoseconds.
- **Shared memory**: memmap2's `map`/`map_mut` use **`MAP_SHARED`** [source: `unix.rs`,
  https://github.com/RazrFalcon/memmap2-rs], so two processes opening the same file get a
  shared zero-copy window with **no synchronization whatsoever**. std primitives are not
  process-shared; wrap updates in seqlocks/atomics or single-writer handoff. `raw_sync` wraps
  OS primitives (process-shared pthread locks on Unix [source]) and pairs with
  `shared_memory`, but last released in 2020 and 2022 respectively, with no published
  benchmarks. Channels cannot cross processes; control plane via Unix sockets, data plane via
  MAP_SHARED.

## 8. Thread-per-core runtime numbers (context, not a recommendation)

ByteDance's committed monoio benchmark data (Xeon Gold 5118, 10 GbE, 2021) [vendor]: Tokio
peaks ~193k QPS at 1 core and ~435k at 4 (1-KiB messages), while thread-per-core Glommio
reaches ~603k and Monoio ~810k at 4 cores; the docs concede Tokio has *lower latency* at a
single core with very few connections. !Send runtimes exist to delete the §4 tax: monoio's
README says data "does not escape the thread on await points", so thread-local storage is
safe. Both models win in different regimes; see `rust-fast-architecture`'s async-runtime
chooser for the decision (work-stealing vs thread-per-core is a service-architecture call,
not a channel call).
https://github.com/monoio-rs/monoio/blob/master/docs/en/benchmark.md
