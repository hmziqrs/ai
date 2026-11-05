# HTTP transport: hyper tuning, client pools, H1/H2/H3 choice

Depth file for the transport side of `rust-service-comms`. Provenance:
**[local]** = measured on an Apple M3 Max (timings on rustc 1.98.1; counts and
behaviour checks on rustc 1.99.1, 2026-11-05); **[3p]** = independent third
party; **[vendor]/[author]** = vendor- or author-reported, not reproduced;
**[source]** = verified by reading crate source or the upstream tracker.

## 1. hyper h2 defaults — from source [source: hyper 1.12.0, `src/proto/h2/server.rs`, `client.rs`]

| Setting | Server default | Client default | Note |
|---|---|---|---|
| initial_conn_window_size | 1 MiB | 5 MiB | already generous vs the 64 KiB spec floor |
| initial_stream_window_size | 1 MiB | 2 MiB | raise both on high-BDP paths |
| max_concurrent_streams | 200 | none set | the server's advertisement; raise for internal APIs |
| max_frame_size | 16 KiB | 16 KiB | |
| max_send_buf_size / stream | 400 KiB | 1 MiB | |
| max_header_list_size | 16 KiB | 16 KiB | JWT/cookie/tracing headers can exceed — size to real p99.9 |
| keep_alive_interval | **disabled** (20 s timeout if enabled) | **disabled** (20 s timeout if enabled) | enable for long-lived conns behind NAT/LBs |
| adaptive_window | false | false | enabling resets both windows to spec 65,535 |

HTTP/1 side [source: hyper 1.12.0, `src/server/conn/http1.rs`, `src/proto/h1/io.rs`]:
`header_read_timeout` 30 s, which applies only with a `Timer` set (without one
hyper logs a warning and drops it; setting it explicitly without a timer
panics); `writev` auto; `max_buf_size` 8 KiB + 400 KiB; **`max_headers` costs
~5%** — headers sit on the stack by default (100 count) and setting
`max_headers` moves them to the heap (hyper's own doc). Header-heavy h1
checklist: `HeaderMap::with_capacity(n)`, `HeaderName/Value::from_static` for
constants; remember the hard cap and the DoS-adaptive "danger state" in the
http crate's Robin-Hood table: an insertion displacing ≥128 entries turns
yellow, then the table grows or, at low load factor, switches to a
collision-resistant hasher. Its index slots store only `{u16 index, u16 hash}`,
so displacement moves 4-byte slots, never header data [source: http 1.5.0,
`src/header/map.rs`]. The docs state a 32,768-entry limit, but inserts failed at
**24,576** distinct names, the 3/4 load limit of the largest table [local count].

## 2. HPACK/h2 2026 economics: upgrade instead of hand-tuning

[source: CHANGELOG + PRs] h2 0.4.16 (2026-08-17) shipped "not holding lock
while flushing" (author-measured single-conn write throughput 2853→4294 MiB/s
@2 workers, PR #918), byte-wide HPACK decode tables (about 13–41% on the
author's Huffman microbenchmarks, PR #926), and encode-buffer reuse (+3.8% on a
multi-thread 100k-req bench, permutation p=0.016, PR #929); 0.4.17 caps the
encoder table at 4 KB; 0.4.18 adds `data_frame_budget` and 0.4.19 improves its
automatic default; 0.4.20 (2026-10-06) optimizes HPACK Huffman coding and
reduces send-buffer locking on receive; 0.4.14 also cut header-value copying.

**Action rule: `cargo update -p h2` before tuning anything else.** Any lockfile
older than 2026-08-17 pins h2 ≤ 0.4.15 and misses all of the above. Check what
you actually resolve with `cargo tree -i h2` [local: fresh tonic 0.14.9 and
hyper 1.12.0 resolve h2 0.4.20].
https://github.com/hyperium/h2/blob/master/CHANGELOG.md

## 3. Clients and connection pools

- **Library choice barely matters end-to-end**: hyper 107.6 / ureq 108.4 /
  reqwest 108.7 ms on one hyperfine run — within 1.01× [3p; measures the whole
  program, not per-request CPU].
  https://github.com/orhun/zig-http-benchmarks — ureq 3.x is blocking with no h2
  dependency and tight pool defaults (10 idle total / 3 per host / 15 s max age —
  CLI-shaped) [source + local, 3.5.1]; reqwest = about 100 crates with default
  features [local count, 0.13.5], async, h2 by default, h3 behind the `http3`
  feature plus `--cfg reqwest_unstable`.
- **One Client/Agent per process.** reqwest's Client is an Arc — clone cheaply,
  never construct per request (new pool + TLS + DNS state each time; the classic
  mistake). hyper-util's pooled client defaults to **90 s idle / unlimited per
  host**, and idle reaping requires a configured `pool_timer` — raw builders have
  none; reqwest wires one [source].
- Keep-alive discipline: match `pool_idle_timeout` to the server/LB idle timeout
  or you race stale connections under burst; hyper-util's pool races a connect
  task against an idle-connection waiter under contention (brief socket spikes;
  `pool_max_idle_per_host` bounds the leftovers); server-side h1 keep-alive is on
  by default, h2 ping keep-alive is off.

## 4. HTTP/1.1 vs HTTP/2 vs HTTP/3

- hyper's maintainer in 2022: "HTTP/2 can be slower, depending on the workflow",
  measuring 2 s vs 4 s on the reporter's code (hyper#3071, closed 2026-08 as too
  general after the h2 work above). The pathological end is actix-web#3841 —
  reqwest→actix+rustls h2 at 41.45 ms/req vs 0.14 ms h1 — traced by the actix
  maintainer to Nagle, because actix-http does not set `TCP_NODELAY` by default:
  h2 slowness is usually configuration/interaction, not intrinsic.
  https://github.com/hyperium/hyper/issues/3071 ,
  https://github.com/actix/actix-web/issues/3841
- **Chooser**: LAN/loopback service-to-service → h1 + keep-alive; h2 for many
  parallel requests over one high-latency link (post-2026-08 changes); h3/QUIC
  when 0-RTT/TTFB dominates — Cloudflare's 2020 experiment measured h3 TTFB 176 vs
  201 ms (12.4% better, from 0-RTT) but a 1-MB transfer slightly *slower* (2.33 vs
  2.30 s) and real-world page loads 1–4% behind h2, which Cloudflare suspected was
  BBR v1 on h2 vs CUBIC on h3 [vendor, https://blog.cloudflare.com/http-3-vs-http-2].
- **QUIC benchmark gaps measure the I/O loop, not the protocol**: the QBench thesis
  measured quinn 1,865 vs quiche-through-its-harness 891 Mbps and points at GSO,
  which its harness lacks (batched reads alone took the harness 469→891; a
  mutex-shared loop spent 84.9% of syscall time in futex). In a 2023 interop run
  quinn was about 16% behind quiche as a sender, and a quinn maintainer suspected
  missing PMTUD (quinn#1320). Benchmark *your* workload.
  https://nsg.ee.ethz.ch/files/public/theses/2024-qbench/thesis-1.pdf

## 5. The hyper HTTP/1 read/write pipeline (what you get for free)

[source] hyper h1 reads the kernel straight into `BytesMut` spare capacity
(`chunk_mut().as_uninit_slice_mut()` + `ReadBuf::uninit` + `advance_mut`) with an
adaptive 8-KiB pow2 strategy; writes gather up to **MAX_WRITEV_BUFS = 64 IoSlices**
per `poll_write_vectored` when the IO reports `is_write_vectored` (pipelining
forces the Flatten strategy).
https://github.com/hyperium/hyper/blob/master/src/proto/h1/io.rs

Measured syscall win for the same discipline in your own code [local]: 8×1-KiB
writes, 200k iterations — 1.239 s serial vs 0.178 s as one writev per batch
(**6.97×**, write target not recorded; the vectored loop still allocates its IoSlice
vec per iteration). On rustc 1.99.1 with the machine busy, `/dev/null`, where the syscall
is the only cost, gave 6.68×, and a Unix socketpair with a live reader gave 0.71–1.35× across
three runs, because the reader and scheduling dominated. If a hot path emits several
buffers per event, coalesce them into one vectored write, and measure on your transport.

The h2 single-connection ceiling that limits *multiplexed* transport — and the
multi-connection spreading rule that fixes it — is covered in `rpc-grpc.md` §1–2.
