# HTTP transport: hyper tuning, client pools, H1/H2/H3

## 1. hyper Defaults (from `hyper` 1.12.0 source)

| h2 Setting | Server default | Client default | Note |
|---|---|---|---|
| `initial_conn_window_size` | 1 MiB | 5 MiB | Raise on high-BDP paths |
| `initial_stream_window_size` | 1 MiB | 2 MiB | Raise on high-BDP paths |
| `max_concurrent_streams` | 200 | none | Raise for internal APIs |
| `max_frame_size` | 16 KiB | 16 KiB | |
| `max_send_buf_size` / stream | 400 KiB | 1 MiB | |
| `max_header_list_size` | 16 KiB | 16 KiB | Size to p99.9 JWT/cookie/trace headers |
| `keep_alive_interval` | **disabled** | **disabled** | 20 s timeout when enabled; turn on behind NAT/LBs |
| `adaptive_window` | false | false | Enabling resets both windows to 65,535 B |

- **HTTP/1.1**: `header_read_timeout` is 30 s (requires a `Timer`; setting it explicitly without one panics). `max_headers` (default 100 on stack) moves headers to heap (~5% cost). Use `HeaderMap::with_capacity(n)` and `HeaderName/Value::from_static`.
- **`http::HeaderMap` limits**: Robin-Hood table caps at **24,576** distinct names (3/4 load of max table; docs state 32,768) and switches to a collision-resistant hasher on >=128-slot displacement.

## 2. Upgrade `h2` Before Hand-Tuning

- `h2` 0.4.16+ dropped lock-holding during flush, added byte-wide HPACK decode tables, and reused encode buffers; 0.4.17–0.4.20 capped encoder tables at 4 KB, added `data_frame_budget`, and cut send-buffer locking on receive.
- Old lockfiles may pin `h2 <= 0.4.15`. Run `cargo tree -i h2` and `cargo update -p h2`.

## 3. Clients & Connection Pools

- **Library overhead**: `hyper`, `ureq`, and `reqwest` sit within ~1% end-to-end. `ureq` 3.x is blocking, no `h2`, CLI-shaped pool (10 idle total, 3/host, 15 s). `reqwest` is async (~100 crates default), `h2` on by default, `h3` behind `http3` + `--cfg reqwest_unstable`.
- **One `Client`/`Agent` per process**: clone freely (Arc-backed); never construct per request.
- **`hyper-util` pool**: defaults to **90 s idle / unlimited per host**, and **requires a configured `pool_timer`** to reap idle connections (`reqwest` wires one; raw builders do not). Match `pool_idle_timeout` to server/LB idle timeout and bound leftovers with `pool_max_idle_per_host`.

## 4. HTTP/1.1 vs HTTP/2 vs HTTP/3 & `writev`

- **LAN/loopback (workload-dependent baseline)**: h1 + keep-alive often beats h2; always ensure `TCP_NODELAY` is enabled (missing it caused 41 ms vs 0.14 ms regressions in reported benches—measure on your path).
- **h3/QUIC**: wins 0-RTT/TTFB (~12% faster TTFB in Cloudflare tests, workload-dependent), but bulk transfers/page loads can trail h2 slightly. QUIC benchmark gaps (e.g. `quinn` vs `quiche`) mostly reflect I/O loop GSO/batching and PMTUD, not protocol limits.
- **Vectored writes**: `hyper` h1 reads straight into `BytesMut` spare capacity (`chunk_mut` + `ReadBuf::uninit` + `advance_mut`) and gathers up to `MAX_WRITEV_BUFS = 64` `IoSlice`s per `poll_write_vectored` (unless pipelining, which flattens). Coalescing small buffers into one `writev` cuts syscall overhead when syscalls dominate (up to ~7x on `/dev/null`, ~0.7–1.35x on live sockets where reader scheduling dominates).

## 5. High-BDP & Header-Heavy Checklist

- Raise `initial_conn_window_size` and `initial_stream_window_size` on high-BDP links (do not enable `adaptive_window` without measuring—it resets windows down to 65,535 B).
- Enable `keep_alive_interval` + `keep_alive_timeout` on long-lived `h2` connections behind NAT or cloud LBs.
- Pre-size `HeaderMap::with_capacity(n)` and use `HeaderName::from_static` / `HeaderValue::from_static` to avoid heap allocations and table resizes.
- Keep `header_read_timeout` paired with a `Timer` on `hyper` h1 servers; calling it without a timer panics.
- Set `pool_idle_timeout` <= server/LB idle timeout and bound `pool_max_idle_per_host` to prevent stale-connection races under burst.
- On `h2` client/server builders, raise `max_header_list_size` above 16 KiB if JWT/tracing headers can exceed it, and raise `max_concurrent_streams` above 200 for internal fan-out.
- Use `hyper-util`'s `TokioExecutor::new()` with `TokioTimer::new()` when configuring `pool_idle_timeout` on raw `hyper-util` clients.
- On `actix-http` / `actix-web`, explicitly enable `TCP_NODELAY` if seeing ~40 ms h2 latency spikes caused by Nagle's algorithm.
