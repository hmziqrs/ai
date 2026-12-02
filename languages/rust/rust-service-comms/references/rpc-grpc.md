# gRPC in Rust: tonic internals, h2 ceiling, connect-rust

## 1. The `h2` Single-Connection Plateau (`h2#531`)

- In `h2`, one `std::sync::Mutex` per connection guards stream bookkeeping (`Streams { inner: Arc<Mutex<Inner>> }`), and `SendBuffer` nests a second `Mutex`.
- **Rule**: once one connection plateaus (e.g., ~36k req/s in single-conn benches—measure your workload), spread load across **multiple distinct connections**. `Channel::clone()` shares the same connection; open separate `Channel`s instead. Proxies multiplexing many streams onto one outbound `h2` connection hit this worst.

## 2. `tonic` Runtime, Channel & Buffer Knobs

- **Runtime (workload-dependent baseline)**: `current_thread` beat `multi_thread` by 25% at 1 CPU (14.47 vs 98.22 ms p99 in `grpc_bench`); past ~8 cores, multiple single-threaded runtimes can outscale one Tokio I/O driver. Measure on your workload.
- **Channel**: `Channel` is a cheap `tower::Buffer` mpsc handle—clone it, never `Endpoint::connect` per request. Use `connect_lazy` at startup, set `http2_keep_alive_interval`, and keep `tcp_nodelay(true)` (`Server::builder()` defaults to `true` while `Server::default()` defaults to `false`; verify per `tonic` version on `Endpoint` and `Server`).
- **Streaming buffers (`BufferSettings`)**: `tonic` eagerly allocates `buffer_size = 8 KiB` per RPC per direction and yields at `32 KiB` (even unary RPCs wrap `tokio_stream::once`). Tune `BufferSettings` down when serving many concurrent RPCs.
- **Load balancing**: `balance_list` / `balance_channel` use `tower::balance::p2c`, but `Connection`'s `Load` impl returns a constant `0` (no in-flight awareness).

## 3. Codec Costs (`prost`)

CPU profiles show `tonic` + `prost` loses time in allocation, `HashMap`s, and string copies rather than `tower`/`h2`:

| Field type | From `&[u8]` | From `Bytes` |
|---|---|---|
| `string` -> `String` | 1 alloc/copy | 1 alloc/copy |
| `bytes` -> `Vec<u8>` | 2 copies (`prost#571`) | 1 copy |
| `bytes` -> `Bytes` | 1 copy | **0 copies** (shares buffer) |

- Use `#[prost(bytes = "bytes")]` or `prost_build::Config::bytes(["."])` and decode from `Bytes`.
- Flatten hot `map<K, V>` fields to `Vec<(K, V)>` at the handler boundary.
- `prost` has no arena and computes `encoded_len` twice on encode (~5% encode overhead). When both ends are Rust, direct conversion or zero-copy formats (`rust-fast-architecture`) can outperform protobuf by 5–9x.

## 4. `connect-rust` vs `grpc/grpc-rust`

- **`connect-rust`**: speaks Connect, gRPC, and gRPC-Web on one listener; Connect unary framing (no 5-B envelope or trailer `HEADERS`) reached ~1.23x gRPC throughput in high-concurrency benches (200k+ req/s avoids ~200k extra h2 `HEADERS` encodes/s; measure on your workload).
- **`tonic` -> `grpc/grpc-rust`**: `tonic` is in bug-fix-only maintenance; the new `grpc` crate (0.9.0, backed by Google's `protobuf` / upb) is a **client-only preview not for production**. Stay on `tonic` in production; `grpc` preserves `tonic`'s codegen interface for future migration.

## 5. Production `tonic` Configuration Checklist

```rust
let ep = Endpoint::from_shared(addr)?
    .tcp_nodelay(true)                                  // verify default per tonic version
    .http2_keep_alive_interval(Duration::from_secs(30))
    .keep_alive_timeout(Duration::from_secs(10));
let ch = ep.connect_lazy();                             // avoid startup connect storms
```

- Check `cargo tree -i h2` to confirm `h2 >= 0.4.16` (0.4.20+ current).
- When one connection saturates (e.g., ~36k req/s in single-conn benches—measure your workload), build a small pool of distinct `Endpoint::connect` `Channel`s instead of cloning one `Channel`.
- For >8 cores, benchmark multiple `current_thread` Tokio runtimes (one per core/listener) vs one `multi_thread` runtime.
