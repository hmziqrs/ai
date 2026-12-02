# rust-service-comms — Sources & Verification

## Verification notes
- Checked against crate source and upstream trackers on 2026-11-05: `hyper` 1.12.0, `h2` 0.4.20 (0.4.16 released 2026-08-17, 0.4.20 released 2026-10-06), `http` 1.5.0, `tonic` 0.14.9, `grpc` 0.9.0 (2026-05-28 preview), `bytes` 1.12.1, `prost` 0.14.4, `rust-protobuf` 3.7.2, `ciborium` 0.2.2, `serde_cbor` 0.11.2, `minicbor` 2.3.0, `rmp-serde` 1.3.1, `apache-avro` 0.22.0, `matchit` 0.9.2, `axum` 0.8.9, `actix-router` 0.5.4, `ureq` 3.5.1, `reqwest` 0.13.5.
- Local measurements on Apple M3 Max: timings on `rustc` 1.98.1; allocation counts, wire bytes, and behaviour checks rerun on `rustc` 1.99.1 (2026-11-05).
- `grpc_bench` #559 latest published run: 2026-04-23 (`tonic` 0.14.5, `h2` 0.4.13, 50 client connections, Xeon Gold 6548N).
- `h2#531` open as of 2026-11-05 (PR #917 conflicted draft).

## URLs
- hyper#3071 (h2 vs h1): https://github.com/hyperium/hyper/issues/3071
- actix-web#3841 (`TCP_NODELAY` / Nagle): https://github.com/actix/actix-web/issues/3841
- Cloudflare HTTP/3 vs HTTP/2 (2020): https://blog.cloudflare.com/http-3-vs-http-2
- QBench 2024 thesis (quinn vs quiche): https://nsg.ee.ethz.ch/files/public/theses/2024-qbench/thesis-1.pdf
- zig-http-benchmarks (hyper/ureq/reqwest): https://github.com/orhun/zig-http-benchmarks
- `h2` CHANGELOG: https://github.com/hyperium/h2/blob/master/CHANGELOG.md
- `hyper` h1 io.rs: https://github.com/hyperium/hyper/blob/master/src/proto/h1/io.rs
- `h2#531` (single-connection mutex): https://github.com/hyperium/h2/issues/531
- `grpc_bench` #559: https://github.com/LesnyRumcajs/grpc_bench/discussions/559
- Greptime protobuf performance (2024): https://greptime.com/blogs/2024-04-09-rust-protobuf-performance
- pgdog replacing protobuf with Rust: https://pgdog.dev/blog/replace-protobuf-with-rust
- `connect-rust`: https://github.com/connectrpc/connect-rust
- gRPC welcomes tonic: https://grpc.io/blog/grpc-welcomes-tonic/
- Lucio Franco — tonic joins grpc: https://luciofranco.com/blog/tonic-joins-grpc/
- `tokio-rs/bytes`: https://github.com/tokio-rs/bytes
- `tonic` decode.rs: https://github.com/grpc/grpc-rust/blob/master/tonic/src/codec/decode.rs
- `rust_serialization_benchmark`: https://github.com/djkoloski/rust_serialization_benchmark
- SOAP in Rust thread: https://users.rust-lang.org/t/how-to-use-soap-in-rust/75596
- `matchit` benchmarks: https://github.com/ibraheemdev/matchit#benchmarks
- `actix-web#3645`: https://github.com/actix/actix-web/issues/3645
- Rust forum thread 139313 (axum middleware): https://users.rust-lang.org/t/139313
- `axum` discussion #3397 (`ServiceBuilder` vs tuple): https://github.com/tokio-rs/axum/discussions/3397
- `tower-http#520` / `#521` (decompression buffer): https://github.com/tower-rs/tower-http/issues/520, https://github.com/tower-rs/tower-http/pull/521
