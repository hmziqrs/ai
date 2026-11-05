---
name: rust-service-comms
description: Wire-stack performance for Rust services — HTTP transport, gRPC, and serialization-format choice. Use when the user says "tune hyper", "why is my HTTP/2 slow", "tonic vs connect", "prost vs rust-protobuf", "reqwest vs ureq", "which serialization format", "CBOR vs msgpack vs protobuf", "gRPC channel pooling", "h2 vs HTTP/1.1 vs HTTP/3", "middleware/router overhead", or asks about connection pools, tonic runtime shape, h2 keep-alive/windows, or request-path bytes::Bytes discipline. Owns hyper/tonic tuning, codec costs, the wire-format tradeoff table, and router/middleware ladders. Does NOT fire on service architecture/thread-per-core/sharding/async runtimes (rust-fast-architecture), rayon/pinning/false sharing (rust-parallel-cache), SIMD crate swaps (rust-simd-crates), vector kernels (rust-simd-kernels), profiling/PGO with no lever (rust-superopt), succinct data structures (rust-succinct-structures), string types/interning (rust-string-perf), or embedded storage/durability (rust-embedded-storage).
---

# Rust Service Comms — HTTP, gRPC, and wire-format speed

The wire side of a Rust service: transport (hyper, HTTP/1.1 vs h2 vs h3,
client pools), the RPC stack (tonic, connect-rust, the grpc/grpc-rust
transition), per-request codecs (prost, rust-protobuf, CBOR, msgpack,
avro, JSON), the buffers they ride on (`bytes::Bytes`), and the
router/middleware layers that sit on top. Versions, defaults, and issue
states were checked against crate source and upstream trackers on
2026-11-05.

## Scope and routing

Hand off instead of covering here:

| If the ask is… | Route to |
|---|---|
| Service architecture: thread-per-core, single-writer vs sharding, contention math, async-runtime choice/tokio tuning, group commit; zero-copy *embedded data* formats (rkyv/Arrow/capnp/flatbuffers/postcard — buffer outlives the request) | `rust-fast-architecture` |
| Rayon, pinning, NUMA, false sharing, concurrent maps, channel choice | `rust-parallel-cache` |
| Adopting a SIMD-accelerated crate | `rust-simd-crates` |
| Writing/diagnosing vector kernels | `rust-simd-kernels` |
| "Make this faster" with no lever chosen; profiling; PGO/BOLT | `rust-superopt` |
| Roaring bitmaps, Elias-Fano, MPHFs, compact tries | `rust-succinct-structures` |
| String type selection, interning, SSO, Cow/case discipline | `rust-string-perf` |
| fjall/redb/LMDB/SQLite, fsync/durability semantics | `rust-embedded-storage` |

Boundary with `rust-fast-architecture`: that skill decides the *shape* of
the service (threads, contention, runtimes); this skill owns everything
between `poll_write` and the decoded handler argument.

## Provenance labels used throughout

- **[local]** — measured on an Apple M3 Max. Timings are from one session
  on rustc 1.98.1; allocation counts, wire bytes, and behaviour checks were
  rerun on rustc 1.99.1 (2026-11-05). Single-host numbers: treat timings as
  directional crossovers and re-measure on your workload.
- **[3p]** — independent third party.
- **[vendor]/[author]** — vendor- or author-reported, not reproduced.
- **[source]** — verified by reading crate source or the upstream tracker.

## Step 0 — triage where the wire time actually goes

Run this ladder before touching config; each step names the section that
fixes it:

1. **Stale h2?** Any lockfile older than 2026-08-17 pins h2 ≤ 0.4.15 and
   misses the flush-lock, HPACK-table, and encode-buffer changes.
   `cargo tree -i h2`; `cargo update -p h2`. Cheapest win on the list.
2. **Wrong protocol for the topology?** h2 multiplexing over LAN/loopback
   can be *slower* than h1+keep-alive (§ Transport chooser).
3. **Connection topology.** One `Client`/`Channel` per process. When one h2
   connection plateaus (about 36k req/s in the one published client
   benchmark), spread over multiple *new* connections — clones share one
   connection (§ RPC-stack checklist).
4. **The codec, not the framework.** On decode-heavy traffic, owned-struct
   decode cost 9.6% allocator + 8.5% map + 6.2% string in one vendor's
   profile, while frameworks sit within 1–2% of each other on echo. Use
   `Bytes`-typed fields decoded from `Bytes`, flatten maps to `Vec<(K,V)>`
   (§ RPC-stack checklist).
5. **Buffer discipline.** `mem::take` on a buffer you keep leaves capacity
   0; the handoff is `split_to(n).freeze()` (§ Buffers).
6. **Middleware that wraps the *body*.** from_fn-style metadata layers are
   ~90–240 ns measured; body-wrapping layers have caused 10× regressions.
   Check TCP_NODELAY before blaming any middleware (§ Router/middleware).
7. Only now tune windows/header limits against measured p99.9 (§ hyper
   checklist).

## Transport chooser: HTTP/1.1 vs h2 vs h3 (digest)

- **LAN/loopback service-to-service → h1 + keep-alive.** hyper's
  maintainer in 2022: "HTTP/2 can be slower, depending on the workflow",
  measuring 2 s vs 4 s on the reporter's code
  (https://github.com/hyperium/hyper/issues/3071, closed 2026-08 as too
  general after the h2 work below). The pathological end is
  actix-web#3841 — reqwest→actix+rustls h2 at 41.45 ms/req vs 0.14 ms h1 —
  which the actix maintainer traced to Nagle: actix-http does not set
  `TCP_NODELAY` by default. h2 slowness is usually
  configuration/interaction, not intrinsic.
- **h2 for many parallel requests over one high-latency link** (after the
  2026-08 h2 changes; see Step 0 #1).
- **h3/QUIC when 0-RTT/TTFB dominates** — Cloudflare's 2020 experiment:
  h3 TTFB 176 vs 201 ms (12.4% better, from 0-RTT) but a 1-MB transfer
  slightly *slower* (2.33 vs 2.30 s) and real-world page loads about 1–4%
  behind h2, which Cloudflare suspected was BBR v1 on h2 vs CUBIC on h3
  [vendor, https://blog.cloudflare.com/http-3-vs-http-2].
- **QUIC benchmark gaps measure the I/O loop, not the protocol**: QBench
  measured quinn 1,865 vs quiche-through-its-harness 891 Mbps and points at
  GSO as the likely cause — benchmark your own workload [3p,
  https://nsg.ee.ethz.ch/files/public/theses/2024-qbench/thesis-1.pdf].

Client libraries: hyper 107.6 / ureq 108.4 / reqwest 108.7 ms on one
hyperfine run — within 1.01× [3p,
https://github.com/orhun/zig-http-benchmarks]. ureq 3.x is blocking with
no h2 dependency and CLI-shaped pool defaults (10 idle total, 3 per host,
15 s). reqwest is async, pulls about 100 crates with default features
[local count, 0.13.5], and gates h3 behind the `http3` feature plus
`--cfg reqwest_unstable`.

Full defaults table, HeaderMap internals, changelog economics, pool
discipline: `references/http-transport.md`.

## hyper checklist (digest)

- **Upgrade h2 before hand-tuning.** 0.4.16 (2026-08-17) stopped holding
  the stream locks while flushing (author-measured single-conn write
  2853→4294 MiB/s @2 workers), moved HPACK decode to byte-wide tables
  (+13–41%), and reuses the encode buffer (+3.8%); 0.4.17 caps the encoder
  table at 4 KB; 0.4.18 adds `data_frame_budget`, 0.4.19 improves its auto
  default; 0.4.20 (2026-10-06) reduces send-buffer locking on receive and
  speeds up HPACK Huffman coding [source: CHANGELOG + PRs].
- Defaults worth knowing [source, hyper 1.12.0, `src/proto/h2/`]: **server**
  windows 1 MiB each, **client** connection 5 MiB and stream 2 MiB,
  server `max_concurrent_streams` 200, `max_header_list_size` 16 KiB on both
  (JWT/cookie/tracing headers can exceed — size to real p99.9), keep-alive
  pings **disabled** (enable behind NAT/LBs), adaptive window off. Raise
  windows on high-BDP paths.
- h1: setting `max_headers` moves headers (default 100, on the stack) to
  the heap at ~5% cost per hyper's doc — prefer `HeaderMap::with_capacity(n)`
  + `from_static` constants; the http crate's table stops at 24,576 distinct
  names [local count, http 1.5.0; its docs say 32,768] with a DoS-adaptive
  danger state [source].
- **One Client/Agent per process** — clones share the pool via Arc;
  constructing per request (new pool + TLS + DNS each time) is the classic
  mistake. hyper-util's pool defaults to 90 s idle / unlimited per host;
  idle reaping needs a configured `pool_timer` (raw hyper-util builders have
  none; reqwest wires one). Match `pool_idle_timeout` to the server/LB idle
  timeout or race stale connections under burst.

## RPC-stack checklist (digest)

- **Runtime shape**: current_thread beat multi_thread by 25% at 1 CPU with
  far better p99 (14.47 vs 98.22 ms) in grpc_bench; past ~8 cores, one
  tonic#1405 reporter saw throughput stop rising and fixed it with multiple
  single-threaded runtimes, blaming tokio's single I/O driver (see also
  tonic#784). Standing number [3p, grpc_bench #559, 2026-04-23, Xeon Gold
  6548N]: tonic current_thread **#1 of 40 at 1 server CPU — 102,754 req/s,
  14.47 ms p99, 14.97 MiB RSS** (1.85× grpc-go at half the memory).
- **Channel discipline**: clone the `Channel` (a cheap tower `Buffer`
  handle), never `Endpoint::connect` per request; `connect_lazy` at startup;
  watch the GoAway reconnect wart (tonic#2185, open). Set
  `http2_keep_alive_interval`. `tcp_nodelay` already defaults to true on both
  `Endpoint` and `Server` in tonic 0.14.9 — leave it on.
- **Connection ceiling**: one `std::sync::Mutex` per h2 connection guards
  stream bookkeeping [source, v0.4.20]; h2#531 is open as of 2026-11-05 and
  the big-mutex refactor (PR #917) is a conflicted, unmerged draft.
  `Channel::clone` does *not* raise throughput (tonic#607); new connections
  do. connect-rust's client bench (h2 0.4.19 in its lockfile) has tonic
  levelling off at 36–37k req/s on one connection, and all stacks within 5%
  over 8 connections [vendor].
- **The codec is where tonic loses** [vendor, connect-rust CPU profile,
  log-ingest at c=64]: tonic+prost = 9.6% allocator + 8.5% HashMap + 6.2%
  string alloc+copy vs ~0–3.6% for zero-copy views. `bytes` fields typed as
  `Bytes` and decoded from `Bytes` are zero-copy; `Vec<u8>` fields from
  `&[u8]` copy twice (prost#571); `String` fields copy once from any input.
  `encoded_len` runs twice on encode, ~5% in one Datadog benchmark
  (prost#1112); flatten map-heavy hot paths to `Vec<(K,V)>`; prost has no
  arena.
- **Streaming buffers**: tonic eagerly allocates 8 KiB per RPC per
  direction, yielding at 32 KiB — "you may find it too expensive" with a lot
  of concurrent RPCs; tune `BufferSettings` [source, tonic 0.14.9
  `src/codec/mod.rs`].
- **Load balancing**: `balance_channel` p2c uses a **constant** load metric
  (`load()` returns 0) — no in-flight awareness [source, tonic 0.14.9
  `transport/channel/service/connection.rs`].
- **connect-rust**: Connect unary framing (no 5-B envelope, no trailer
  HEADERS) = **1.23× gRPC** at c=256 on the same server (245,173 vs 199,574
  req/s) [vendor, https://github.com/connectrpc/connect-rust].
- **Ecosystem**: tonic moved to grpc/grpc-rust (2026-05) and takes bug fixes
  only; the new `grpc` crate is still 0.9.0, a client-only preview "not
  recommended for any production use" that keeps tonic's codegen interface. **Stay on
  tonic for production until that status changes.**
  (https://grpc.io/blog/grpc-welcomes-tonic/ ,
  https://luciofranco.com/blog/tonic-joins-grpc/)

Full detail, watch-item status, war stories: `references/rpc-grpc.md`.

## Wire-format chooser (digest)

[local, 1,000 mixed orders, length-delimited streams; versions as measured]

| codec | size vs JSON | enc MB/s | dec MB/s | headline rule |
|---|---|---|---|---|
| prost 0.14.4 | 0.46× | 1,329 | 317 | drops unknown fields on re-encode |
| rust-protobuf 3.7.2 | 0.46× (byte-identical) | 1,226 | 328 | preserves unknown fields |
| ciborium 0.2.2 | 0.77× | 1,870 | 222 | fastest encode, slow non-avro decode |
| serde_cbor 0.11.2 | 0.77× (identical wire) | 1,643 | 458 | crate dead — use ciborium |
| minicbor 2.3.0 | 0.43× | 1,636 | 603 | fastest decoder, indexed fields |
| rmp-serde 1.3.1 | 0.43× (**arrays by default**) | 1,086 | 355 | brittle unless `with_struct_map()` |
| apache-avro 0.22 | 0.41× | 293 | 87 | schema-registry ecosystems only |
| serde_json | 1.00× | 1,179 | 438 | anchor |

- **prost vs rust-protobuf is policy, not speed** (wire-identical, decode
  within 3–11%): re-encoding unknown-versioned messages — proxies, relays,
  sidecars — requires rust-protobuf (measured: prost 322→278 B silent strip;
  rust-protobuf 322→322).
- **Wire mechanics**: `sintN` for negative-heavy fields (negative varints
  cost 10 bytes); field numbers 1–15 cost one tag byte; `oneof` costs zero
  wire bytes — *moving a field into one* is the break.
- **CBOR/msgpack**: serde_cbor is dead (repo archived, last release 2021) —
  ciborium is byte-identical on the wire but inverts the speed profile;
  minicbor is the fastest decoder. rmp-serde writes struct-*arrays* by
  default — field-order-brittle; choose `with_struct_map()` consciously.
- **avro**: actively maintained but pays an intermediate-`Value` tax
  (87 MB/s decode locally, ~11–29× behind serde_avro_fast on 0.22 [local]);
  derive schemas (u64 maps to a nonstandard Fixed). Pick it only for
  schema-registry ecosystems.
- **SOAP: no maintained end-to-end Rust stack as of 2026-11** — hand-roll
  envelope templating over reqwest + quick-xml/yaserde with manual
  `xsi:type` dispatch [source].

Full table with evolution models, avro detail, crate-name traps:
`references/wire-formats.md`.

## Zero-copy buffer discipline (digest)

- `bytes::Bytes` clone/slice/`split_to`/`freeze` are **O(1) pointer
  arithmetic**; an unshared Vec-backed Bytes never pays refcounting (lazy
  promotion on first clone); unique `into_vec` reattaches the allocation in
  place; **bytes 1.12.1 has no internal free-list pool** [source + local
  asserts, https://github.com/tokio-rs/bytes].
- **Never `mem::take` a buffer you keep** — it leaves capacity 0 and the hot
  loop re-allocates. The keep-the-buffer handoff is `split_to(n).freeze()`
  (give away a view, retain the remainder).
- The tonic pipeline is already one-allocation socket→message
  (`copy_to_bytes` = `split_to(len).freeze()`); only `Bytes`-typed fields keep
  that benefit through decode.
- Several buffers per event → one vectored write: hyper gathers up to 64
  IoSlices; 8×1-KiB writes ran **about 7× faster** as one writev per batch when
  the syscall is the main cost [local, `/dev/null`: 6.68×]. With a live socket reader on a
  busy machine the gain fell to 0.7–1.35×, so measure on your transport.
- Don't rely on move-elision for big values — heap-allocate when address
  stability matters (moving a `Vec`/`Bytes` is a 3–4-word copy).

Depth: `references/wire-formats.md` §5.

## Router and middleware cost ladders (digest)

**Routing** [local, criterion, identical 130-route GitHub-API tables]:
matchit 0.9.2 = **38.5 ns/match**, position-insensitive (17–26 ns; 10.2
unmatched). axum's main branch pins that version; released axum 0.8.9 still
pins `=0.8.4`. actix-router 0.5.4 = **4.07 µs/match** — its `recognize` is a
**linear scan running one compiled regex per dynamic candidate**, so cost
sweeps 12.7 ns (depth-1 static win) → about 5.65 µs (last route) → 7.53 µs
(full-scan 404). Quote the ~100× gap as **route-count-dependent**, never as a
constant; real actix-web apps pay the scan per App/Scope level, so nesting
scopes shrinks each scan. Open refactor: actix-web#3645 (sibling PR #3649
closed unmerged). https://github.com/ibraheemdev/matchit#benchmarks (author
table, same shape); https://github.com/actix/actix-web/issues/3645

Bench trap, verified [local]: actix-router 0.5.x treats `:param` colon syntax
as literal text, and so does matchit 0.9 — porting an old colon route list
silently measures all-miss scans.

**Middleware**: axum `middleware::from_fn` costs **~90–240 ns per layer per
request** [local, dispatch-only: 88–116 ns in an earlier run, 208–241 ns in three runs on
rustc 1.99.1 with the machine busy] and exactly **2 heap allocations** per layer
[local count, axum 0.8.9, wrapping a concrete `Service`], vs 0 allocations
for a hand-written `Service` with a concrete `Future`; three from_fn layers =
285–379 ns vs 31–35 ns hand-written in the earlier run, 708–813 ns vs 38–44 ns in
those three. `Router::layer` adds route boxing on top:
counted through the router, a hand-written layer costs 3–4 allocations and
from_fn 6–8. For a whole stack, one framework author reports 40.5k vs 42.2k
req/s against raw axum and 13–19 µs in Criterion [3p,
https://users.rust-lang.org/t/139313]; the "5.9 µs" in that thread does not
follow from those rates, which differ by about 1 µs per request.

The dangerous layers wrap the **body stream**: tower-http decompression was a
**10× throughput regression** in Deno's proxy benchmark (fresh 64-B `BytesMut`
per `poll_frame`), fixed in 0.6.1 by a persistent 4096-B buffer. A Sentry Relay
engineer reported 4× less time reading and decompressing request bodies and 50%
lower average latency after upgrading, and attributes it to that fix [3p].
CompressionLayer waits for the encoder before sending, so parts of a streaming
body arrive late or all at once (#292, open) — **never put SSE/multipart behind
it**. ServeFile on a 10-KB file ran 2.8× behind reading the file per request
and 5.8× behind serving it from memory (#480, tower-http 0.5.2). Before blaming
middleware for latency, set **TCP_NODELAY** — the "~100× ServeDir" report was
Nagle's algorithm (#352→hyper#3187). No measured-overhead figures turned up for
TraceLayer/CorsLayer/TimeoutLayer/RequestBodyLimitLayer — budget them by
measuring. `ServiceBuilder` vs tuple `.layer((...))`: same runtime performance
per the axum maintainer (https://github.com/tokio-rs/axum/discussions/3397).
https://github.com/tower-rs/tower-http/issues/520 ,
https://github.com/tower-rs/tower-http/pull/521

## Verification and standing watch items (as of 2026-11-05)

- `cargo tree -i h2` — confirm ≥ 0.4.16 (current: 0.4.20); fix with
  `cargo update -p h2`.
- h2#531 (single-connection mutex) open; PR #917 an unmerged draft with
  conflicts — re-check quarterly or when an h2 release note mentions locking.
- grpc_bench's latest published run is 2026-04-23 (tonic 0.14.5, h2 0.4.13, 50
  client connections baked in) — no run since measures current h2.
- The `grpc` crate (grpc/grpc-rust) is still a 0.9.0 preview; its own README
  says so, and connect-rust's client table is the one end-to-end number found on it.
- All [local] timings are single-host Apple Silicon — re-measure ratios on your
  workload before quoting absolutes.

## Reference files

| File | Read when |
|---|---|
| `references/http-transport.md` | Tuning hyper (h1/h2 defaults from source, HeaderMap internals, `max_headers` cost), deciding whether the h2 0.4.16+ upgrades matter, picking h1/h2/h3, client/pool discipline, the hyper h1 read/write (writev) pipeline |
| `references/rpc-grpc.md` | Anything tonic/gRPC: the h2 #531/#917 watch item and multi-connection rule, runtime shape, Channel/BufferSettings/load-balancing internals, prost codec costs and war stories, connect-rust framing numbers, the grpc/grpc-rust transition and stay-on-tonic verdict |
| `references/wire-formats.md` | Choosing a serialization format (full tradeoff table + evolution models), prost-vs-rust-protobuf unknown-fields rule, protobuf wire mechanics, CBOR/msgpack traps, the avro record, the SOAP negative result, `bytes::Bytes` design and zero-copy borrowing rules |
