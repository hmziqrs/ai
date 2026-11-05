# gRPC in Rust: tonic internals, the h2 ceiling, connect-rust, grpc/grpc-rust

Depth file for the RPC-stack side of `rust-service-comms`. Provenance:
**[local]** = measured on an Apple M3 Max (timings on rustc 1.98.1; counts and
behaviour checks on rustc 1.99.1, 2026-11-05); **[3p]** = independent third
party; **[vendor]/[author]** = vendor- or author-reported, not reproduced;
**[source]** = verified by reading crate source or the upstream tracker.

## 1. The h2 single-connection plateau (standing watch item)

Mechanism, confirmed in v0.4.20 source [source]: one `std::sync::Mutex` per
connection guards stream bookkeeping — `Streams { inner: Arc<Mutex<Inner>> }`
(`src/proto/streams/streams.rs`), `reserve_capacity` acquires it, and the send
path nests a second `SendBuffer` Mutex. Issue hyperium/h2#531 ("Library does not
scale with multiple cores", open since 2021) is **open as of 2026-11-05**. The
structural fix — PR #917, which splits the big mutex — is an **unmerged draft with
merge conflicts** and no milestone. The maintainer relays testers' reports of
15–40% on multi-threaded workloads, without methodology in the thread. Jun–Jul
2026 testing found deadlocks and a cold-CPU cliff (24 vs 5,897 req/s after 45 s
idle), which the maintainer says were since fixed on the branch. h2 0.4.16 only
narrowed the write path (see `http-transport.md` §2), and 0.4.20 reduced
send-buffer locking on receive.

Decision rules:

- Spread clients over **multiple new connections** once one connection plateaus —
  tonic#607: cloning a `Channel` five times gave the same throughput as one, while
  5 separate channels per server took that reporter from about 30k to 170k QPS
  (tonic 0.4.1, 2021). Proxies aggregating many streams onto one outbound h2
  connection are the worst case by the same logic.
- Treat "36k req/s" as one benchmark's plateau, not a constant. connect-rust's
  client table (closed loop, 64-byte echo, Xeon Platinum 8488C, added 2026-09 with
  h2 0.4.19 in its lockfile) has tonic at 36,044 with 16 in flight and 36,414 with
  64, while its own transports reach 41–42k. So the plateau survives the 0.4.16
  changes [vendor].
- Fresh tonic 0.14.9 resolves h2 0.4.20 [local, `cargo tree -i h2`]; lockfiles
  older than 2026-08-17 pin h2 ≤ 0.4.15 — `cargo update -p h2`.
- Re-check quarterly or when an h2 release note mentions locking.
- Corollary for reading benchmarks: grpc_bench #559 (below) ran h2 0.4.13 with 50
  client connections baked in, so it never measured the plateau.

https://github.com/hyperium/h2/issues/531

## 2. Standing numbers and runtime shape

[3p, grpc_bench discussion #559, 2026-04-23, Xeon Gold 6548N]: `rust_tonic_st`
(tonic 0.14.5, h2 0.4.13, current_thread runtime) was **#1 of 40 at 1 server CPU —
102,754 req/s, 14.47 ms p99, 14.97 MiB RSS** (1.85× grpc-go at half the memory); at
4 CPUs tonic_mt 136,638 req/s vs java_vertx_grpc 149,776 at 333 MiB. It is the
latest published run as of 2026-11-05.

- **Runtime shape is a real lever**: current_thread beat multi_thread by 25% at
  1 CPU with far better p99 (14.47 vs 98.22 ms). Past ~8 cores, a tonic#1405
  reporter saw throughput stop rising at about 10% CPU on a 32-core instance, and
  fixed it with multiple single-threaded runtimes, blaming tokio's single I/O driver
  rather than the h2 mutex. tonic#784 reports the same direction on one runtime.
- Set `http2_keep_alive_interval` on the channel. `tcp_nodelay` already defaults to
  true on `Endpoint` and on `Server` [source, 0.14.9].
- **Channel discipline**: the `Channel` is a tower `Buffer` handle over a background
  task (a cheap mpsc clone) — clone it freely, never `Endpoint::connect` per request;
  `connect_lazy` at startup avoids connect storms; GoAway handling has a known wart
  (tonic#2185, open). Client stack per endpoint is AddOrigin → UserAgent → GrpcTimeout
  → optional ConcurrencyLimit/RateLimit → Reconnect → hyper h2 SendRequest [source].
- **Streaming buffers**: tonic eagerly allocates `buffer_size` (default 8 KiB) per RPC
  per direction, growing in 8-KiB increments, batching until `yield_threshold` (32
  KiB) — the source comment warns "you may find it too expensive" with a lot of
  concurrent RPCs; tune via custom `BufferSettings` [source: tonic 0.14.9,
  `src/codec/mod.rs`]. Encoding is unary = streaming n=1 through the same machinery
  (`tokio_stream::once`) — no separate fast path.
- **Load balancing**: `balance_list`/`balance_channel` build tower p2c — but
  `impl Load for Connection` returns a **constant** 0: no in-flight/queue awareness
  [source: `transport/channel/service/connection.rs`]. Dynamic membership via
  `Change::Insert/Remove` (open bug reports #2257, #2049); xDS is the alpha
  `tonic-xds` crate (0.1.0-alpha.4).
- **Add connections when one plateaus**: with 64 in flight over 8 connections, all
  stacks in connect-rust's table are within 5% (tonic 302,701 req/s, up from 36,414
  on one) [vendor].

https://github.com/LesnyRumcajs/grpc_bench/discussions/559

## 3. The codec is where tonic loses, not the tower/h2 layers

[vendor: connect-rust CPU profile, log-ingest at c=64, ~22-KB batches] tonic+prost
spent **9.6% allocator + 8.5% HashMap ops + 6.2% string alloc+copy** vs ~0–3.6% for
zero-copy views; on 8-connection echo the frameworks are within 1–2%. Rules that
follow:

- **Choose field types, not only the input type.** Allocations per decode of one
  4-KiB field [local count, prost 0.14.4]:

  | Field type | from `&[u8]` | from `Bytes` |
  |---|---|---|
  | `string` → `String` | 1 | 1 |
  | `bytes` → `Vec<u8>` | 2 (the double copy in prost#571) | 1 |
  | `bytes` → `Bytes` | 1 | **0** (shares the input buffer) |

  So decoding from `Bytes` helps only `bytes` fields, and zero copy needs
  `#[prost(bytes = "bytes")]` or `prost_build::Config::bytes(["."])`. String fields
  copy once either way. buffa's tables show the payoff is shape-dependent [3p,
  self-interested]: that config roughly triples decode on bytes-heavy MediaFrame
  (6,002→18,432 MiB/s) and changes the other four shapes by −13% to −1%.
- `encoded_len` is computed twice on encode, ~5% of encode time in Datadog's benchmark
  (prost#1112, open).
- prost has **no arena**; owned `String`/`Vec`/`HashMap` fields are the design cost —
  flatten map-heavy hot paths to `Vec<(K, V)>` at the handler boundary.
- Greptime's war story (same shape, 2024): protobuf decode 12% of CPU; pooling +
  clear-not-drop took 7.3→2.7 ms; a naive `Bytes` zero-copy first *regressed*
  (2.7→3.4 ms) until a specialized path hit 1.62 ms (~4.5× overall).
  https://greptime.com/blogs/2024-04-09-rust-protobuf-performance
- Measured locally [local]: prost 0.14.4 varint decode 496.5M/s (1.74 GB/s) vs encode
  109.5M/s (the per-byte `put_u8` path) on a mixed distribution — the decode loop is a
  single-byte fast path plus a fully-unrolled 32-bit-split loop; tonic's own decode
  bench 2,855 MB/s (100-B chunks) → 15,608 MB/s (10-KiB messages). A prost SIMD-varint
  prototype was "mostly a wash" in macrobenchmarks (prost#279, still open).
- Removing protobuf when both ends are Rust: pgdog replaced prost (de)serialization of
  libpg_query ASTs with direct conversion — parse 5.45×, deparse 9.64×, +25% in pgbench
  [author, https://pgdog.dev/blog/replace-protobuf-with-rust].

The tonic decode pipeline itself (one persistent `BytesMut` per stream, a borrowed
`DecodeBuf` window, `copy_to_bytes` = `split_to(len).freeze()` — one allocation from
socket to decoded message) is detailed in `wire-formats.md` §5.

## 4. connect-rust and the framing delta

**connectrpc (connect-rust)**: tower-based server speaking Connect/gRPC/gRPC-Web on one
listener, benchmarked with Anthropic's zero-copy **buffa** as its proto library, on a
Xeon Platinum 8488C. Framing result [vendor]: Connect unary (no 5-B envelope, no trailer
HEADERS) = **1.23× gRPC** at c=256 (245,173 vs 199,574 req/s on the same server) — at
200k+ req/s, gRPC trailers ≈ 200k extra h2 HEADERS encodes per second. gRPC-protocol
fortunes: connectrpc 199,574 vs tonic 192,127 (−4%) [vendor, connect-rust README].
https://github.com/connectrpc/connect-rust

## 5. The grpc/grpc-rust transition — stay on tonic

**tonic → grpc/grpc-rust** (2026-05): hyperium/tonic was transferred into the gRPC
project. tonic is bug-fix-only ("not accepting any significant new features", a status
that continues "for the foreseeable future"; it keeps shipping fixes, now 0.14.9). The
new `grpc` crate is still 0.9.0 (2026-05-28): a preview whose README says "not
recommended for any production use", whose public surface is client-only, and which
depends on tonic for its generated-code interface. Its `grpc-protobuf` companion pairs
with Google's `protobuf` 4.34 (upb), not prost. gRPC promises the tonic codegen interface
stays supported, so moving is meant to be a channel change.

Codec expectation from buffa's bare-metal tables [3p, self-interested; prost 0.13,
protobuf 4.33.1, Xeon Platinum 8488C]: prost **encodes** 2.6–3.8× faster than protobuf-v4
on 4 of 5 message shapes (protobuf-v4 leads only on AnalyticsEvent, about 1.3×). Decode
is mixed: protobuf-v4 runs from 47% slower (GoogleMessage1) to 83% faster (MediaFrame)
than plain prost, but 40% behind prost with `Bytes` fields on MediaFrame. Beyond
connect-rust's client table, no end-to-end numbers exist on the new crate yet.

**Verdict: stay on tonic for production until the `grpc` crate drops its preview status.**
https://grpc.io/blog/grpc-welcomes-tonic/ ,
https://luciofranco.com/blog/tonic-joins-grpc/
