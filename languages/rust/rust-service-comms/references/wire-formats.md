# Wire formats and zero-copy buffer discipline

## 1. Codec Tradeoff Table

1,000 mixed orders, length-delimited streams:

| Codec | Size vs JSON | Enc MB/s | Dec MB/s | Evolution model |
|---|---|---|---|---|
| `prost` | 0.46x | 1,329 | 317 | Field numbers; **drops unknown fields** on re-encode |
| `rust-protobuf` | 0.46x | 1,226 | 328 | Identical wire; **preserves unknown fields** |
| `ciborium` | 0.77x | 1,870 | 222 | Named maps; replaces dead `serde_cbor` |
| `serde_cbor` | 0.77x | 1,643 | 458 | **Dead/unmaintained** (RUSTSEC-2021-0127) |
| `minicbor` | 0.43x | 1,636 | 603 | Positional index discipline; fastest decoder |
| `rmp-serde` | 0.43x | 1,086 | 355 | **Arrays by default**; use `with_struct_map()` |
| `apache-avro` | 0.41x | 293 | 87 | Writer/reader schema resolution |
| `serde_json` | 1.00x | 1,179 | 438 | Baseline |

## 2. `prost` vs `rust-protobuf` & Protobuf Mechanics

- **Unknown fields**: use raw byte passthrough for a transparent relay. When a relay must mutate known fields, parse into a `rust-protobuf` 3.x message, change fields on that same value, and serialize it. `special_fields` retains unknown fields; rebuilding from known fields loses them. Verify by encoding a message with a newer schema, changing only the relay's known fields, and decoding the result with the newer schema. Assert unchanged values for unknown fields separately from the requested mutations. Equivalent decoded contents can have different wire bytes. [Rust protobuf unknown fields](https://docs.rs/protobuf/3.7.2/protobuf/struct.UnknownFields.html)

```rust
use protobuf::Message;

fn update_progress(wire: &[u8], count: u32) -> protobuf::Result<Vec<u8>> {
    let mut message = relay_schema::Progress::parse_from_bytes(wire)?;
    message.count = count;
    message.write_to_bytes()
}
```

Here `relay_schema::Progress` is the generated message for the relay's schema. Test an added field using a second generated type. As a negative control, construct a new relay message populated with known fields and show the newer reader loses the added field. Also test malformed input to confirm the relay handles decode errors.
- **Crate trap**: `protobuf` on crates.io mixes `rust-protobuf` 3.x (stable) and Google's 4.x upb line (pre-release versions).
- **Wire sizing**: negative `int32`/`int64` varints always cost **10 bytes** (11 with tag)—use `sintN` (ZigZag, 2 B for -1) for negative-heavy fields. Field numbers `1..=15` use 1 tag byte (`16+` use 2). `oneof` adds **0 wire bytes**, but moving an existing field into a `oneof` breaks compatibility. 2 GiB message cap.

## 3. CBOR, msgpack, Avro, SOAP

- **CBOR**: `ciborium` is wire-identical to `serde_cbor` (fast encode, slower decode); `minicbor` is fastest on decode via indexed fields.
- **msgpack (`rmp-serde`)**: defaults to positional arrays (field-order-brittle); call `.with_struct_map()` for JSON-like schema evolution. Keep `>= 1.1.1` for `Raw`/`RawRef` UTF-8 soundness (RUSTSEC-2022-0092).
- **Avro (`apache-avro`)**: pays an intermediate-`Value` + validation tax (~11–29x slower than `serde_avro_fast`). Derive schemas (`u64` maps to nonstandard `Fixed`); reader schemas need `default` on added fields. Use only for schema-registry ecosystems.
- **SOAP**: no maintained end-to-end Rust stack; hand-roll envelope templates over `reqwest` + `quick-xml`/`yaserde` with manual `xsi:type` dispatch.

## 4. `bytes::Bytes` & Borrowing Rules

- **`bytes::Bytes` (4 `usize`s)**: static, promotable `Vec` (`KIND_VEC`, 0 refcount until first clone), or `Shared` heap header (`KIND_ARC`, `#[cold]` CAS on first clone). `slice`/`split_to`/`split_off`/`freeze` are O(1); `is_unique()` gates `into_vec()` in-place reuse. `Bytes::from_owner` wraps external memory (e.g. mmap) behind a refcount.
- **`BytesMut` recycling**: `split_to(n).freeze()` can share a frame without copying its payload and preserves the suffix capacity. An outstanding frame can pin the prefix. `mem::take` instead replaces the whole receive buffer with an empty one.
- **`tonic` pipeline**: field-level sharing depends on the actual decoder input and field representation. Count allocations through the socket, decompressor and codec before claiming that a complete path is zero-copy.
- **Moves & `Cow`**: Rust has no guaranteed move elision for large stack structs; heap-allocate for address stability (`Vec`/`Bytes` moves are 3–4 words). `Cow::Borrowed` shares pointers until the first `to_mut()`, which copies once.
- **`MaybeUninit` caveat**: OS demand-zeroing means `vec![0; 64 MiB]` can look cheap (~5.6 us on macOS); `MaybeUninit`'s reliable win is **reused** buffers and avoiding double writes, not fresh OS pages.

```rust
// Keep buffer capacity across frames in a read loop
while buf.len() >= frame_len {
    let msg_bytes = buf.split_to(frame_len).freeze(); // O(1), buf retains spare capacity
    handle(msg_bytes);
}
```
