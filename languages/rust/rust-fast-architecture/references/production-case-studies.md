# Production case studies

Eight case studies behind this skill's pattern list. Each number is the cited source's
own report and none was reproduced for this skill. Every source was re-read on 2026-11-05
unless a line says otherwise. Labels: **[vendor]** is the company behind the system,
**[author]** is a single author or project, **[3p]** is someone other than the project
under test. Sources are at the end of each section.

Related material: allocator and eviction decisions are in
`rust-parallel-cache/references/cache-eviction-allocators.md`; benchmark-gate methodology
is in `rust-superopt/references/measurement.md`.

## 1. Cloudflare's DNS cache: frozen-data memory layout [vendor]

System: Big Pineapple, the Rust and Tokio platform behind 1.1.1.1, with over 250 **billion**
cache entries fleet-wide, so 1 wasted byte per entry is 250 GB. Five layout-level changes
took the benchmarked per-entry footprint **953 → 420 B (−56%)** while making the cache
*faster* (inserts 625k → 893k/s, +43%; lookup 828 → 670 ns, −19%). In a staged production
rollout, per-instance resident memory fell 9.3 → 5.3 GB at p99 and 6.5 → 3.8 GB at p90,
about 100 TB fleet-wide (the post's equivalent: the RAM in 130 Gen 13 servers). The
ordering below is the lesson: each step is generic Rust, and the last one is the payoff.

1. **`Vec<T>`/`String` → `Box<[T]>`/`Box<str>` for write-once data.** A cached entry is
   built once and never modified, so Vec's 8-byte capacity field plus growth slack are pure
   waste. 8 such fields × 8 B = 64 B per entry (over 15 TB fleet-wide). Cheapest win:
   `into_boxed_slice()` and `into_boxed_str()` at build time.
2. **Padding-aware struct surgery.** Merge sub-lists into one buffer plus small integer
   offsets when counts are protocol-bounded (their answer/authority/additional lists became
   one list plus two `u16` offsets, saving 28 B per entry), and pack booleans into a bitflag.
   Rust rounds a struct's size up to a multiple of its alignment, so *removing small fields
   can shrink the struct by more than the fields themselves*. Audit with
   `-Zprint-type-sizes` (nightly only) before optimizing.
3. **Key-derived field elision.** `owner: Option<Box<Name>>`, where `None` means "equal to
   the key's value"; reconstruct at read time from the key that is already in hand. Generic
   kernel: derive a repeated field from the key instead of storing it. (The DNS-specific
   trick, owner == qname, does not transfer; the kernel does.)
4. **Box only the rare-huge enum variants.** `RecordData` was sized by its largest variant
   (NAPTR 136 B, making the enum 144 B with tag and padding) while A (4 B) and AAAA (16 B)
   are over 80% of traffic. Boxing only the large variants saves 120 B per A/AAAA record,
   and the post states the costs: allocator size-class rounding (a 40 B MX request rounds to
   48 B) and pointer-chasing locality loss. The next step removes both, so **boxing is an
   intermediate step, not the end state.**
5. **Hot immutable payload as one length-prefixed blob plus memcpy-on-read.** Store the
   record data as raw bytes in one `Box<[u8]>` (2-byte length prefixes), built with a
   **reusable scratch buffer** that persists across insertions and then one allocation plus
   memcpy (which avoids the allocator's inability to reclaim a shrunken Vec's tail). On read,
   A, AAAA, TXT and DNSSEC records copy verbatim into the response; only name-bearing types
   re-parse, for compression. In their benchmarks this change alone gave −5% lookup latency
   and +13% insert throughput.

Measurement method, the most reusable part of the post: a custom allocator wrapping `System`
that counts allocations and bytes per entry, paired insert-throughput and lookup-latency
benchmarks (so space wins can't hide speed losses), a synthetic mix calibrated to production
(56/25/19% A/AAAA/TXT), and production validation through p90/p99 resident memory read at
**steady-state plateaus, not post-restart dips**. Full recipe:
`rust-parallel-cache/references/cache-eviction-allocators.md`.

Scale caveat: work out your own entry count first. 64 B per entry is 64 MB at 10⁶ entries and
16 TB at the post's 250 billion. At small scale, do these for the allocation-count and locality
gains, not the headline.

Sources: https://blog.cloudflare.com/dns-cache-memory-optimization-1111/ (2026-08-27);
https://blog.cloudflare.com/big-pineapple-intro/ (2023-02-28: ARC eviction and
consistent-hash-to-peer placement; may be outdated).

## 2. Pingora: threading model, the 1% hunt, and count-min sketches [vendor]

**Why nginx broke**, and the generic lesson: nginx pins each request to one worker
*process*, so (a) CPU-heavy or blocking requests slow other requests on that worker, and (b)
**connection pools are per-worker, so the reuse ratio degrades as you add workers**,
multiplying TCP/TLS handshakes. Pingora is one multithreaded process with work stealing
(Tokio), so connection pools and shared state span all threads, with most shared items reached
through atomically refcounted references rather than mutex-guarded shared memory. Reported at
over 1T req/day: ~70% less CPU, 67% less memory, TTFB −5 ms median and −80 ms p95 (attributed
to connection reuse, not faster code), and one customer's origin-connection reuse 87.1% →
99.92% (160× fewer new connections).

**trie-hard: flipping the iteration direction.** A header-stripping hot path compared each
request's 10–30 headers against a list of 100+ internal names, once per request. Inverting the
loop (iterate the request's headers, test membership in the internal set) took it 3.65 → 1.53 µs.
A purpose-built [trie](https://github.com/cloudflare/trie-hard) (one contiguous allocation, node
relationships packed in integer bits) reached 0.93 µs, and 1.71% → 0.34% of the CPU of a
35M-req/s service. The **validation loop** is the transferable part: predict CPU% from criterion
ratios, then verify with statistical stack-trace sampling in production (predicted 0.43%, measured
0.34%). Rule: when comparing a small dynamic set against a large static one, iterate the small one.

**pingora-limits: probabilistic counting before exact state.** A lock-free
[count-min sketch](https://github.com/cloudflare/pingora/blob/1adcb3815b70d6594379db044b5aa67f9bc1af76/pingora-limits/src/estimator.rs)
counts inflight events per customer, server IP and hostname. Vendor benchmark with 1M keys on a
Debian VM on an M1 MacBook Pro:

| Per event | pingora-limits | `Mutex<HashMap>` | `DashMap` |
|---|---|---|---|
| One thread | 10 ns | 51 ns | 43 ns |
| Eight threads | 212 ns | 1505 ns | 212 ns |
| Peak memory | 26 KB | 53 MB | 36 MB |

So under contention its speed only ties DashMap; memory is the larger win. Production parameters
give a theoretical collision chance of about 1/2^52 between two unrelated customers. The sketch
can overestimate, so where false positives are unacceptable the post suggests it as a first-stage
filter, with only events over a threshold going to an exact hash table.

**ecdysis: zero-downtime restarts.** `fork()` + `execve()` a fresh binary, pass the listening
socket fds through a named pipe, the child signals readiness, the parent drains and closes. It
explicitly rejects `SO_REUSEPORT`, because a connection can sit in the accept queue of a process
that is about to exit. In production since 2021 across 330+ data centers, with Tokio and systemd
integrations. Unix only.

Sources:
https://blog.cloudflare.com/how-we-built-pingora-the-proxy-that-connects-cloudflare-to-the-internet/ ;
https://blog.cloudflare.com/pingora-saving-compute-1-percent-at-a-time/ ;
https://blog.cloudflare.com/how-pingora-keeps-count ;
https://blog.cloudflare.com/ecdysis-rust-graceful-restarts/

## 3. GitHub Blackbird: shard by content hash, ingest by similarity [vendor]

115 TB of code and 15.5B documents, served at about 100 ms p99 per shard (one core per query,
so an upper bound near 640 QPS on a 64-core host), where grep-style scan math yields 0.01 QPS on
the same 2,048-core cluster. Three transferable design decisions:

1. **Shard by content hash (Git blob object ID).** Even distribution, no hot servers, and dedup
   falls out: 115 TB → about 28 TB of unique content → a 25 TB index that *includes* a compressed
   copy of all unique content. One Kafka partition per shard, and message ordering is what provides
   commit-level query consistency.
2. **Delta indexing with similarity-ordered ingest.** Repositories are crawled by diffing against a
   parent in a delta tree. The ingest order comes from a probabilistic set-similarity structure (their
   "geometric filter", in the MinHash/HyperLogLog class) plus an **approximate minimum spanning tree
   over the repository-similarity graph**, computed in minutes for 90% of the delta-compression
   benefit. A full re-index takes about 18 h at about 120k docs/s.
3. **Dynamic sparse ngrams.** Bigrams aren't selective enough, quadgrams take too much space, and
   follow-mask bitmasks on trigrams "saturate too quickly to be useful". Sparse grams pick variable-length
   intervals by bigram weight.

Source: https://github.blog/engineering/the-technology-behind-githubs-new-code-search/

## 4. Latency is a scheduling property: Zed's project search [vendor]

Throughput already matched ripgrep, but first-match latency was seconds: a fire-and-forget pipeline
let cheap "does this file have a match" scans starve the rare "confirm all matches in this file"
task. Fix: per-thread **priority polling (`select_biased!`)** so match confirmation runs ahead of
scanning new candidates. On the Rust compiler repository, first match went from 16.8 s to 32 ms
(~524×) while *total* time stayed close (16.8 → 13.96 s). Rule: when a parallel pipeline mixes cheap
filtering and rare expensive confirmation, bias the poll order and **measure first-result latency
separately from total time**. The same codebase has the opposite caution: a rope micro-optimization
measured 57× in a micro-benchmark, while the real method was "up to 70%" faster. Micro wins decay at
macro scale.

Sources: https://zed.dev/blog/nerd-sniped-project-search ;
https://zed.dev/blog/zed-decoded-rope-optimizations-part-1

## 5. Component wins ≠ system wins: three counterexamples

- **ast-grep** [author]: its author rewrote tree-sitter's C core in Rust for +29.7% parse throughput,
  but the *application* got slower at first. The first arena reserved a large virtual-memory region
  **per parser**, and thousands of per-file reservations caused syscall and page-table churn. Compact
  child indexes also moved some parser time into tree traversal. Fixes: an ordinary small allocation
  that grows on demand, and a tree reader that resolves each group of children once. With later parser
  tuning, the end-to-end run reached −22.2% user CPU against the C build. An early arena growth strategy
  also pushed peak memory on a TypeScript stress corpus to 1.04 GiB before several rounds brought it to
  91.2 MiB. Never report the component number as the system number.
  Source: https://ast-grep.github.io/blog/tree-sitter-rust-rewrite
- **Discord's Go→Rust Read States rewrite** [vendor]: latency and CPU spiked about every 2 minutes,
  because Go forces a GC at least every 2 minutes and the collector had to scan the entire LRU cache.
  Shrinking the cache made spikes smaller but *worsened* p99 (more database loads). The Rust rewrite won
  latency, CPU and memory together. Law: **a GC that scans large long-lived structures couples your cache
  size to your tail latency.** Their ScyllaDB migration also used **request coalescing** to shield hot
  partitions: the first request spins up a worker task, later requests find it and subscribe, so the
  database is queried once. That migration went from 177 Cassandra nodes to 72 ScyllaDB nodes, moving
  messages at up to 3.2M/s (migration throughput, not steady-state serving).
  Sources: https://discord.com/blog/why-discord-is-switching-from-go-to-rust ;
  https://discord.com/blog/how-discord-stores-trillions-of-messages
- **Figma's metadata map** [vendor]: replacing a per-node `BTreeMap<u16, pointer>` (over 60% of a file's
  memory) with a flat sorted vector gave almost 25% less memory on large files, 20% less across the fleet,
  and −20% p99 deserialize. A fancier `Vec<u64>` layout that stuffs the field ID into the pointer's spare
  16 bits should have used exactly 20% less data but delivered about 5%, because **RSS ≠ allocated memory**.
  It has not been put into production. Measure resident size, not theoretical layout size.
  Source: https://www.figma.com/blog/supporting-faster-file-load-times-with-memory-optimizations-in-rust/

## 6. Cache tiers, ring math, and the kernel boundary

- **uv's install-time cache** [vendor]: one global module cache avoids re-downloading and re-building
  dependencies, with **hardlinks or Copy-on-Write** on supported filesystems to minimize disk use. The post
  reports 8–10× over pip without caching and 80–115× with a warm cache, so report cold and warm benchmarks
  separately. Source: https://astral.sh/blog/uv
- **Consistent-hash ring sizing** (Cloudflare's Pingora Backend Router, −100 TB) [vendor]: don't cargo-cult
  160 hashes per server. CV = √((N−1)/(Nk+1)); with weights multiplying the base, the last 90% of hashes bought
  a 0.7% error reduction, while 32-bit birthday collisions *add* error at high k. They cut hashes per server by
  90% and packed ring points to 6 bytes. A `u16` index stored as a raw byte array with `from_ne_bytes` avoids the
  alignment padding that returns a `u16`-containing struct to 8 B, without `#[repr(packed)]`
  ([`PointV2`](https://github.com/cloudflare/pingora/blob/1adcb3815b70d6594379db044b5aa67f9bc1af76/pingora-ketama/src/lib.rs),
  behind the crate's `v2` feature). The packing alone cut consistent-hashing memory 25%. Migration craft: old and
  new rings resident together, ring selection stable per request hash, rollout layered by data center.
  Source: https://blog.cloudflare.com/saving-100-tb-of-ram-with-math/
- **io_uring guardrails** (mixed provenance):
  - Batch submissions: 4,001 → 79 `io_uring_enter` calls per 1,000 client requests once submissions are combined
    and the completion queue drained [vendor, Red Hat; **unverified here**, because the page refuses automated
    fetches, and a search confirmed only its batching advice, not these figures].
  - io_uring trailed epoll about 3× in streaming mode at 64-byte buffers (506k vs 1565k QPS, one connection,
    kernel 6.0.7) in an echo test built on Alibaba's PhotonLibOS [3p]. The gap narrows with buffer size (183k vs 224k
    at 16 KiB). **This one is disputed:** liburing's maintainer doubted it was apples-to-apples and got 50% from two-minute
    tweaks, after which the reporter still measured 660k vs 1200k. The issue closed in 2024 with no shared conclusion.
    The reporter's workaround: use the ring as the *event system* and psync read/write as the *mover*.
  - **O_DIRECT takes away kernel readahead** [author, one guest VM, Turso PR]: Turso's one-entry-at-a-time io_uring
    path became about 196k 4-KiB device requests; a 32-page application readahead window collapsed that to about 16k
    (91–93% merged). Even so, the io_uring backend lost to plain syscalls on TPC-H Q6 (8.55 s vs 3.02 s). SQPOLL's kernel
    thread took 65% of cycles, and removing it cut system time a lot while wall time got slightly worse.
  - glommio's docs require at least 512 KiB of locked memory (`memlock`) for one executor, more for several.
  - Buffer ownership: completion-based I/O traits must take ownership, because a dropped future releases the borrow while
    the operation may still be queued and cancellation can't be guaranteed in time (monoio's "async rent" doc).

  Sources: https://developers.redhat.com/articles/2023/04/12/why-you-should-use-iouring-network-io ;
  https://github.com/axboe/liburing/issues/536 ; https://frn.sh/io-uring/ ;
  https://github.com/glommio/glommio#readme ;
  https://github.com/bytedance/monoio/blob/2a6dca134b90081db2e2b20e1e050fceda276859/docs/en/why-async-rent.md
- **Preserve zero-copy copy shapes**: one innocent logging wrapper around a file stream defeated Go's sendfile fast
  path and cost about 3.4× the server CPU per byte at similar loopback throughput [author]. The rule applies to any runtime
  that special-cases copy shapes, including `std::io::copy`, which uses `copy_file_range`, `sendfile` or `splice` on
  Linux where it can.
- **kTLS + splice is an enabler, not the main win** [vendor, Tensorlake; single host, one connection over loopback]: replacing
  an L7 proxy with L4 forwarding plus kTLS and `splice` took a transfer from 1.12 to 2.50 GB/s and 0.90 to 0.49 CPU-s/GB.
  Measured separately, deleting the L7 hop gave 1.12 → 2.07 GB/s and 0.90 → 0.50, while kTLS + `splice` added 2.07 → 2.50 GB/s and
  0.50 → 0.49. The handshake stays in userspace, keys go in through `setsockopt`, and short request/response calls see no gain.
  In Rust, the [`ktls`](https://github.com/rustls/ktls) crate is the matching piece for rustls (6.0.2, last release 2025-04).
- **`MSG_ZEROCOPY`** is "generally only effective at writes over around 10 KB", per the kernel docs, because it swaps per-byte
  copies for page accounting and completion notifications.

  Sources: https://segflow.github.io/post/zero-copy-sendfile-splice/ ;
  https://www.tensorlake.ai/blog/near-zero-overhead-sandbox-networking ;
  https://doc.rust-lang.org/std/io/fn.copy.html ;
  https://docs.kernel.org/networking/msg_zerocopy.html

## 7. rustls: win by staying out of the data path [author]

All numbers are project-reported by the rustls team and its funders (bare metal, ASLR off for the Ampere reports, memory-buffer
transport to isolate CPU cost).

- **The cipher is not the differentiator.** On an Ampere Altra, the three crypto libraries' AES-256-GCM benchmarks ran within
  0.2% (2268, 2267 and 2264 MB/s for BoringSSL, aws-lc and OpenSSL), yet rustls 0.23.15 trailed slightly in throughput. When cipher
  kernels are equal, framing, buffering and copies decide. https://rustls.dev/perf/2024-10-31-arm64/
- **An API-forced extra copy cost 7–17%**: in early 2024, rustls 0.22.0's receive throughput on AES suites was 7–17% below OpenSSL
  3.2.0's because the API forced one additional buffer copy, an API design flaw and not a crypto one. The post said work to remove
  it was ongoing. https://www.memorysafety.org/blog/rustls-performance/
- **Allocator as a TLS throughput lever**: jemalloc "more than doubles the throughput for outgoing data transfers" compared with
  glibc malloc (same post), so the send path is allocation-sensitive.
- **The ticket-path contention fix** (rustls 0.23.17): `TicketSwitcher` held a **mutex around all ticket operations**, serializing
  every ticket creation and resumption. [PR 2193](https://github.com/rustls/rustls/pull/2193) added `TicketRotator` behind an
  **RwLock, so "there is no contention at all in the common case"**, with the write lock needed only for rotation (every 6 h by
  default in the aws-lc-rs ticketer at tag `v/0.23.46`). The target on the 80-core Ampere Altra rig is handshakes per second per thread
  as "a flat, horizontal line up to 80 threads". The results are charts, so no figure is quoted here. Handshake-latency spread at 80
  threads: rustls < BoringSSL < OpenSSL 3.4 < OpenSSL 3.0.
  https://rustls.dev/perf/2024-11-28-threading/
- **Dynamic dispatch at the provider boundary measured free here**: selecting the crypto backend through `&'static dyn CryptoProvider`
  ([PR 1448](https://github.com/rustls/rustls/pull/1448)) had "a mildly positive effect on handshake latency, and no effect at all in
  other scenarios" (first memorysafety post above). The inference for your own code: dispatch dynamically at provider or architecture
  boundaries, statically inside per-byte kernels, and measure it.
- Their CI discipline is worth copying: **instruction counts and wall-clock on every PR**, automated PR comments with Cachegrind diffs,
  per-scenario significance thresholds derived from each scenario's own noise, and a dedicated bare-metal server (same post).
- March 2026 status: rustls 0.23.37 with aws-lc-rs 1.16.0 placed first in 14 of 16 tests against OpenSSL 3.6.1 and BoringSSL (per-core
  measurements; the page names no CPU). The planned "split mode" in rustls 0.24 (separate sender and receiver objects per connection,
  usable from two threads) is intended to roughly double total throughput for a connection, for applications that can use a connection
  full duplex; the post says a future report will confirm it. As of 2026-11-05, crates.io's latest rustls is still 0.23.46.
  https://www.memorysafety.org/blog/26q1-rustls-performance/

## 8. wgpu arcanization: share by cloning the handle [vendor]

The canonical read-heavy-registry contention fix. wgpu's `Hub` held resource arrays behind locks needed even for *reads*, "held for a
non-negligible duration", which hurt multithreaded performance. The fix moved resources behind `Arc<T>`, so **in many cases locks are
held only while cloning the Arc**, and data is then read outside the critical section. Bevy's testing on an early revision: shadow-pass
command encoding in parallel with main passes gave a **45% frame-time reduction on the bistro scene**, and "without arcanization, lock
contention is too high to significantly improve performance". It shipped in wgpu 0.19.

wgpu v22's notes credit a later series of changes toward `Arc`-based resource tracking with improvements "on the order of 40% or more of
some workloads", and separately list "Improve performance of .submit() by 39-64% (.submit() + .poll() by 22-32%)" for
[PR 5910](https://github.com/gfx-rs/wgpu/pull/5910), which removed the "triage suspected" machinery and broke cycles with weak references.
Neither figure belongs to arcanization itself.

Generalizes: whenever a lock guards a lookup table of immutable resources, `Arc`-clone out of the lock instead of copying or reading the
data under it. https://gfx-rs.github.io/2023/11/24/arcanization.html ;
https://github.com/gfx-rs/wgpu/releases/tag/v22.0.0

Related executor economics from the same ecosystem (Bevy 0.14): waking a thread with a cold cache can take up to 30 µs, so run the scheduler
at the *end* of each task on the already-awake thread (context switches per schedule run reduced "by 1-3 times", about 30 µs per schedule),
and merge micro-tasks below the wake-cost floor (20+ event-update systems into one cut the schedule from 140 µs to 25 µs). Full note:
"Warm-thread scheduling economics" in `rust-parallel-cache`'s `SKILL.md`.
https://github.com/bevyengine/bevy-website/blob/a5017eb70f8d236c749c50ba204e084276249001/release-content/0.14/release-notes/11906_Run_the_multithreaded_executor_at_the_end_of_each_system_t.md
