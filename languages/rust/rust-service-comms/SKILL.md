---
name: rust-service-comms
description: "Optimize Rust wire-stack performance: hyper/HTTP1/h2/h3 transport, tonic/connect-rust gRPC, prost/rust-protobuf/CBOR/msgpack/avro codecs, bytes::Bytes zero-copy discipline, and axum/tower-http router & middleware overhead."
---

# Rust Service Comms

Wire-side performance between `poll_write` and decoded handler arguments: HTTP transport, gRPC/RPC, codecs, `bytes::Bytes`, and routers/middleware.

## Routing

- Service architecture (thread-per-core, sharding, Tokio tuning, group commit) & embedded zero-copy formats (`rkyv`, Arrow, `capnp`, `flatbuffers`, `postcard`) -> `rust-fast-architecture`
- Rayon, thread pinning, NUMA, false sharing, concurrent maps, channels -> `rust-parallel-cache`
- Profiling/PGO triage -> `rust-superopt` | Compact sets/tries -> `rust-succinct-structures`
- String types -> `rust-string-perf` | Local storage -> `rust-embedded-storage`

## Step 0: Wire Triage Ladder

1. **Stale `h2`?** Lockfiles pinning `h2 <= 0.4.15` miss lockless flush, byte-wide HPACK tables, and encode-buffer reuse. Check `cargo tree -i h2`; run `cargo update -p h2` (>= 0.4.16).
2. **Wrong protocol?** HTTP/2 over LAN/loopback can be slower than HTTP/1.1 + keep-alive (check `TCP_NODELAY` too).
3. **Connection topology**: reuse a client per upstream/configuration. One endpoint connection multiplexes many in-flight HTTP/2 streams, and cloning a tonic `Channel` shares its buffered service. Try a bounded pool of independent connections only after measuring stream limits, queue time, or connection-level contention.
4. **Codec, not framework**: use `#[prost(bytes = "bytes")]` decoded from `Bytes`; flatten hot maps to `Vec<(K, V)>`.
5. **Buffer discipline**: `split_to(n).freeze()`, never `mem::take` on a reusable buffer.
6. **Body-wrapping middleware**: `CompressionLayer`/`DecompressionLayer` can stall streams or regress 10x on old versions; check `TCP_NODELAY` first.
7. Only then tune hyper h2 windows/header limits against measured p99.9.

## Transport & hyper (`references/http-transport.md`)

- **Protocol (workload-dependent—measure on target path)**: LAN/loopback often favors **h1 + keep-alive**; many parallel streams over high-latency links favor **h2**; 0-RTT/TTFB-bound paths favor **h3/QUIC** (bulk transfer can trail h2).
- **Clients**: one `reqwest::Client` / `ureq::Agent` per process. `hyper-util` pools default to 90 s idle / unlimited per host and need an explicit `pool_timer` to reap idle connections (`reqwest` wires one).
- **hyper h2 defaults**: server windows 1 MiB, client 5 MiB conn / 2 MiB stream, `max_concurrent_streams` 200, `max_header_list_size` 16 KiB (raise for large JWT/cookies), keep-alive pings **disabled** (enable behind NAT/LBs).
- **hyper h1**: `max_headers` moves headers from stack (100) to heap (~5% cost); prefer `HeaderMap::with_capacity(n)` + `from_static`.

## gRPC / tonic (`references/rpc-grpc.md`)

- **Runtime shape (workload-dependent baseline)**: `current_thread` beat `multi_thread` by 25% at 1 CPU with much lower p99 in `grpc_bench`; past ~8 cores, multiple single-threaded runtimes can outscale one Tokio I/O driver. Measure on your workload.
- **h2 single-connection ceiling**: one `Mutex` per h2 connection guards stream bookkeeping (`h2#531`). Add connections when one plateaus; `Channel::clone` shares the same connection.
- **tonic knobs**: `connect_lazy` at startup; enable `http2_keep_alive_interval`; `Server::builder()` sets `tcp_nodelay(true)` by default while `Server::default()` sets `false` (verify per `tonic` version); tune `BufferSettings` (default 8 KiB/direction/RPC, 32 KiB yield) for high concurrency. `balance_channel` p2c uses constant load `0` (no in-flight awareness).
- **Ecosystem**: `tonic` is in bug-fix-only mode under `grpc/grpc-rust`; the new `grpc` crate (0.9.0) is a client-only preview—**stay on `tonic` for production**. `connect-rust` Connect unary framing reached ~1.23x gRPC in high-concurrency benches (no 5-B envelope or trailer `HEADERS`).

## Wire Formats & Buffers (`references/wire-formats.md`)

Reference codec baselines (workload-dependent—measure on your payloads):

| Codec | Size vs JSON | Enc MB/s | Dec MB/s | Rule |
|---|---|---|---|---|
| `prost` | 0.46x | 1,329 | 317 | **Drops unknown fields** on re-encode |
| `rust-protobuf` | 0.46x | 1,226 | 328 | **Preserves unknown fields** (use for proxies/relays) |
| `ciborium` | 0.77x | 1,870 | 222 | Replaces dead `serde_cbor` (identical wire) |
| `minicbor` | 0.43x | 1,636 | 603 | Fastest decoder; indexed fields |
| `rmp-serde` | 0.43x | 1,086 | 355 | Arrays by default (brittle); use `with_struct_map()` |
| `apache-avro` | 0.41x | 293 | 87 | Schema-registry only (`Value` tax; `u64` -> `Fixed`) |
| `serde_json` | 1.00x | 1,179 | 438 | Baseline |

- **Copy cost**: a protobuf `bytes` field mapped to `Bytes` can share the input when the decoder buffer supports it. Profile framing, decoding, and compression separately before changing the codec. Compare CPU, allocated bytes, payload size and p99 on the same small/large and compressible/incompressible traffic.
- **Localize copies**: profile from incoming frame allocation through decode, mutation, encode, and output buffering. Report allocation sites and bytes copied per message by stage. Measure compression disabled and at the configured level, with the same traffic, and confirm already-compressed payloads avoid a second compression pass. Record message rate, wire bytes, CPU, queue time, and end-to-end p99 in the same runs.
- **Relays that mutate**: keep and update the parsed message when using a backend that preserves unknown fields. Rebuilding a message from known fields can discard them. Verify with a writer and reader using the newer schema.
- **`bytes::Bytes`**: O(1) slice/clone/`split_to`/`freeze`, lazy arc promotion on first clone; no internal free-list pool. Coalesce multi-buffer writes into vectored `writev` (hyper gathers up to 64 `IoSlice`s).

```rust
// build.rs: map proto `bytes` fields to bytes::Bytes instead of Vec<u8>
prost_build::Config::new().bytes(["."]).compile_protos(&["proto/svc.proto"], &["proto"])?;

// Reusable framing buffer: keep capacity instead of mem::take
let frame = recv_buf.split_to(frame_len).freeze();
```

## Router & Middleware Overhead

- **Routers (reference baselines)**: `matchit` (~38.5 ns/match) vs `actix-router` (linear regex scan over dynamic routes: 12.7 ns static to ~7.5 us 404; nest scopes to shrink scans). Trap: both treat `:param` as literal text (use `{param}`).
- **Middleware**: `axum::middleware::from_fn` costs ~90–240 ns + 2 allocs/layer (hand-written `Service` = 0 allocs; `Router::layer` adds route boxing). `ServiceBuilder` and tuple `.layer((...))` have identical runtime cost.
- **Body layers**: check the installed `tower-http` version and active predicate. Current `CompressionLayer` defaults skip `text/event-stream`, but custom middleware and proxies can still buffer. Compare event arrival at the same endpoint direct and through the proxy with `curl -N`; test time to first event, idle heartbeat delivery, and slow clients.
- **SSE**: configure Axum `Sse::keep_alive` below the shortest intermediary idle timeout. Configure the proxy to stream the response (for Nginx, `proxy_buffering off` or an honored `X-Accel-Buffering: no`). Bound queues and define overload behavior: drop replaceable updates or disconnect lagging clients and replay by event ID or require resync. Keep fan-out off the publisher's critical path.

## Pitfalls

- **`Channel::clone()` does not scale past 1 connection**: all clones share one `h2` `Mutex`; open distinct `Channel`s when throughput plateaus.
- **`mem::take(&mut buf)` on reusable `BytesMut`**: replaces the buffer with an empty one. `split_to(n).freeze()` keeps the remaining capacity, while the handed-off frame can hold its prefix alive. Measure retained memory and copies with realistic frame lifetimes.
- **Missing `pool_timer` on `hyper-util` pools**: idle connections are never reaped without a timer; `reqwest` wires one automatically.
- **Colon params in `matchit`/`actix-router`**: `:id` is matched literally; use `{id}`.
- **`sintN` vs `intN` in protobuf**: negative `int32`/`int64` varints always cost 10 bytes (11 with tag); use `sintN` for negative-heavy fields.
- **`oneof` compatibility**: `oneof` adds 0 wire bytes, but moving an existing field into a `oneof` is a breaking change.

## Reference Files

| File | Read when |
|---|---|
| `references/http-transport.md` | hyper h1/h2 defaults, `HeaderMap` internals, `h2` >= 0.4.16 changes, client pool discipline, `writev` |
| `references/rpc-grpc.md` | `h2#531` mutex ceiling, `tonic` runtime/`BufferSettings`/LB internals, `prost` codec costs, `connect-rust` vs `grpc` |
| `references/wire-formats.md` | Full codec tradeoff table, `prost` vs `rust-protobuf`, protobuf wire mechanics, CBOR/msgpack/avro/SOAP, `Bytes` internals |
