# Wire formats and zero-copy buffer discipline

Depth file for the serialization side of `rust-service-comms`. Provenance:
**[local]** = measured on an Apple M3 Max (timings on rustc 1.98.1; counts, wire
bytes, and behaviour checks on rustc 1.99.1, 2026-11-05); **[3p]** = independent
third party; **[vendor]/[author]** = vendor- or author-reported, not reproduced;
**[source]** = verified by reading crate source or the upstream tracker.

## 1. The tradeoff table

First-party bench [local: 1,000 mixed orders, length-delimited streams; versions
as measured]:

| codec | size vs JSON | enc MB/s | dec MB/s | evolution model |
|---|---|---|---|---|
| prost 0.14.4 | 0.46× | 1,329 | 317 | field numbers; unknown fields **dropped** on re-encode |
| rust-protobuf 3.7.2 | 0.46× (byte-identical) | 1,226 | 328 | same wire; unknown fields **preserved** |
| ciborium 0.2.2 | 0.77× (named maps) | 1,870 | 222 | self-describing, JSON-like |
| serde_cbor 0.11.2 | 0.77× (byte-identical to ciborium) | 1,643 | 458 | same wire as ciborium — **crate dead** |
| minicbor 2.3.0 | 0.43× (indexed) | 1,636 | 603 | positional index discipline |
| rmp-serde 1.3.1 | 0.43× (**arrays by default**) | 1,086 | 355 | positional unless `with_struct_map()` |
| apache-avro 0.22 (OCF) | 0.41× | 293 | 87 | writer/reader schema resolution |
| serde_json (anchor) | 1.00× | 1,179 | 438 | — |

Local limits that travel with these numbers: single-host Apple Silicon, avro
benched via the OCF `Value` path only — treat as directional, re-measure on your
workload.

## 2. prost vs rust-protobuf is policy, not speed

Both emit byte-identical wire streams and decode within 3–11% locally. djkoloski's
suite has prost ahead of `protobuf` 3.7.2 on both encode and decode, for example
951 µs vs 1.33 ms encode on its first dataset [3p,
https://github.com/djkoloski/rust_serialization_benchmark]. The decision-relevant
difference, measured [local]: decode v2 bytes with a v1 type and re-encode — **prost
silently strips unknown fields (322→278 B; 16→6 B in a minimal rerun); rust-protobuf
round-trips them (322→322; 16→16)** via `special_fields`. Proxies/relays/sidecars
re-encoding unknown-versioned messages must use rust-protobuf (or preserve raw bytes).
Crate-name trap: `protobuf` on crates.io carries both rust-protobuf 3.x (latest stable
3.7.2) and Google's 4.36.x line, published as pre-release-style versions.

## 3. Wire mechanics that decide size

All counted with prost [local]:

- Negative int32/64 varints always take 10 bytes (11 with the tag) → `sintN`
  (ZigZag, 2 bytes total for −1) for negative-heavy fields.
- Field numbers 1–15 cost one tag byte; 16 costs two. Packed repeated is the proto3
  default and backward-compatible.
- `oneof` costs **zero wire bytes** (a member encodes identically to a plain field
  with the same tag); moving an existing field into an existing oneof is the
  compatibility break.
- 2-GiB message cap.

## 4. CBOR, msgpack, avro, SOAP

- **CBOR**: serde_cbor is dead (repo archived, last release 2021; RustSec lists a
  stack-overflow flaw, RUSTSEC-2019-0025, and an unmaintained notice,
  RUSTSEC-2021-0127) — **ciborium produced byte-identical output locally**, so
  migration changes nothing on the wire; but ciborium inverts the speed profile
  (fastest encode 1,870 MB/s, slowest non-avro decode 222 MB/s); minicbor is the
  fastest decoder (603 MB/s) and smallest via indexed fields. CBOR's 0.77× vs
  msgpack's 0.43× is serde's named-map default, not the format: with named fields
  both came to the same 14 bytes on a two-field struct [local].
- **msgpack trap**: rmp-serde encodes serde structs as positional arrays by default
  (`is_named` branch in `src/encode.rs`; first byte `0x92` on that struct) — compact but
  field-order-brittle; `with_struct_map()` buys JSON-like evolution at CBOR-like size
  (`0x82`). Choose consciously; the default is the brittle one. `Raw`/`RawRef` were
  unsound on invalid UTF-8 before 1.1.1 (RUSTSEC-2022-0092) — stay current on untrusted
  input.
- **avro**: apache-avro is actively maintained (0.22.0 2026-08, a 0.23.0-rc0 exists,
  repo pushed 2026-11). But it pays an intermediate-`Value` + per-append-validation tax:
  87 MB/s decode (OCF Value path) vs protobuf's 317–328 locally; a deser-only head-to-head
  vs serde_avro_fast measured 15–38× gaps (against 0.21) and ~11–29× (0.22) [local
  replication of the author's bench; 0.22's rework recovered only ~20–30%]. Its own
  benches self-compare, so the published x11/x20 figures are serde_avro_fast author
  numbers. Maintainers acknowledge the overhead qualitatively (#310 user flamegraph:
  `ResolvedSchema::try_from` = 80.26% of `from_avro_datum`, closed 2026-01; #322 open).
  Rust quirks: u64 → nonstandard `Fixed("org.apache.avro.rust.u64")`, u32→long [source] —
  derive schemas; reader schema must carry `default` for every added field. Pick avro
  only for schema-registry ecosystems.
- **SOAP: no maintained end-to-end stack as of 2026-11** [source: crates.io + repo
  states]: soap-rs last pushed in 2018 and never published, savon archived (last release
  2020), strong-xml dormant since 2021. yaserde came back with 0.13.x in 2026-10 after a
  23-month gap, and xsd-parser (1.6.0) is alive, but both are XML layers, not SOAP stacks.
  Working pattern: hand-rolled envelope templating over reqwest + quick-xml/yaserde with
  manual `xsi:type` dispatch.
  https://users.rust-lang.org/t/how-to-use-soap-in-rust/75596

## 5. Zero-copy buffer discipline

**Moves**: Rust guarantees no copy elision — a big value's address does not survive a
move once observed; heap-allocate (`Box`/`Vec`/`Bytes`) when address stability matters;
moving a `Vec`/`Bytes` is a 3–4-word copy with the data pointer preserved.

**`bytes::Bytes` (1.12.1) — the canonical shared-buffer design** [source + local
asserts]: exactly 4 usizes (ptr, len, `AtomicPtr` data, `&'static Vtable`); the data
pointer is tagged KIND_ARC/KIND_VEC; three backing kinds — static (clone is a no-op),
exact-size Vec (PROMOTABLE: raw pointer rides the tag, zero header until first clone),
len<cap Vec (SHARED header). **Lazy promotion**: an unshared Vec-backed Bytes never pays
refcounting; the first possible clone promotes to `Shared { ref_cnt: 2 }` via CAS
(`#[cold]`). `slice`/`split_to`/`split_off`/`freeze` are O(1) pointer arithmetic
(pointer-preservation asserted locally); unique `into_vec` **reattaches the allocation in
place** (same pointer, no alloc); shared forces a deep copy; `is_unique()` gates in-place
mutation. BytesMut recycling = original-capacity memory (1-KiB floor, pow2 to 2¹⁷) +
`reserve`'s shift-back reclaim; **1.12.1 has no free-list pool**, so do not plan around
one. `Bytes::from_owner` wraps external memory (mmap) behind a refcount.
https://github.com/tokio-rs/bytes

**End-to-end pipeline** [source]: tonic decodes one persistent BytesMut per stream through
a borrowed `DecodeBuf` window; `copy_to_bytes` on BytesMut is `split_to(len).freeze()` —
**one allocation from socket to decoded message** when the message field is `Bytes`; the
encode side batches into 8-KiB per-RPC buffers with a 32-KiB yield threshold (see
`rpc-grpc.md` §2 BufferSettings).
https://github.com/grpc/grpc-rust/blob/master/tonic/src/codec/decode.rs

**Borrowing rules** (demonstrated locally [local] unless marked): `Cow::Borrowed` shares the
pointer; the **first** `to_mut()` is the one copy — `reserve(n)` before mutation or push
reallocates. `mem::take` on a buffer leaves **capacity 0** — the hot loop re-allocates; the
keep-the-buffer handoff is `split_to(n).freeze()` (give away a view, retain the remainder
with its capacity: 8,092 of 8,192 bytes after handing off 100); `mem::replace` with a fresh
buffer amortizes the swap, not the alloc. `ManuallyDrop` + forget-exactly-once is how bytes
steals a Vec's parts; `from_raw_parts` reattachment needs the same-allocator pointer, len
initialized elements, and the *real* capacity [source]. MaybeUninit rules: validity
invariants always apply; uninitialized memory has no fixed value; padding need not be
initialized [source]. Caveat: `vec![0; 64 MiB]` took 5.6 µs on macOS (zero-fill-on-demand) —
"MaybeUninit avoids the memset" is allocator/OS-dependent for fresh allocations; its reliable
wins are reused memory and never writing bytes twice.

For the sibling question — zero-copy *embedded data* formats (rkyv, capnp, flatbuffers, Arrow,
postcard), where the buffer outlives the request and you consume a slice of a large structure —
that decision lives in `rust-fast-architecture`'s parse-vs-zero-copy section; this file covers
the per-request service codecs.
