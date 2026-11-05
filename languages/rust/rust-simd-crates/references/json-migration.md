# serde_json → simd-json / sonic-rs migration

Data as of 2026-11-05 (crates.io API plus greps of the published tarballs). Vendor
benchmark numbers are **vendor-reported**; none were reproduced here. On stable 1.99.1,
simd-json 0.19.0 and sonic-rs 0.5.10 both parsed a typed test document on an M3 Max and
agreed with serde_json; that is a smoke test, not a benchmark.

## Decision: which crate, or neither

| Constraint | Pick | Why |
|---|---|---|
| One binary that runs anywhere, can change the API | **simd-json** | Runtime-dispatched on x86 (AVX2/SSE4.2/native fallback); NEON on aarch64; stable Rust, no build flags; MSRV 1.88 |
| The serde-shaped API must survive (serde derive, `json!`, `serde_json::Value`-like ergonomics), or you control every build | **sonic-rs** | Near drop-in, migration doc exists, vendor bench is faster than simd-json — but compile-time SIMD: on x86_64 it silently runs a fallback path without `avx2`+`pclmulqdq` compiled in |
| Only string *escaping* is hot (serialization side) | **json-escape-simd** (napi-rs) | Its README says the implementation is from sonic-rs; vendor CI bench 56.23 ns vs serde_json 111.65 ns on short strings, AVX2 |
| Untyped partial access (read a few fields off big docs) | **sonic-rs `lazyvalue`** | `to_lazyvalue`/`get_from_str`/`get_many` — pointer-style access without building a DOM |
| You're on non-x86_64/non-aarch64 | neither | sonic-rs README: other architectures are "fallback and maybe very slower"; simd-json has wasm simd128 + a native fallback — check whether SIMD even pays |
| Typed deserialization dominated, floats-heavy | often std is fine | Rust std adopted the fast-float (Lemire) algorithm — float parsing in std is already algorithmically fast |

**Benchmark first**: run a quick criterion A/B — serde_json vs simd-json vs sonic-rs on
the user's **own payload shapes** — before any migration. simd-json is API-invasive and
sonic-rs constrains build flags; both costs need a measured win to justify. Sanity-check
against the vendor numbers: sonic-rs twitter struct 827.74 µs vs simd_json 1.0872 ms vs
serde_json 2.2895 ms (~2.8× over serde_json, Xeon 8260, vendor); sonic-rs also claims
simd-json on untyped parse (vendor).

## simd-json (0.19.0, 2026-10-27; 24.3M / 6.29M DL)

Dispatch: runtime by default (the `runtime-detection` feature is on by default, and only
affects x86) — AVX2 when `avx2` and `pclmulqdq` are both detected, else SSE4.2, else a
native Rust fallback; NEON on aarch64; wasm simd128 at compile time (`src/lib.rs`, the
`Deserializer::algorithm` variants). `algorithm()` returned NEON on an M3 Max with
stable 1.99.1. **No build flags needed.**

The API deltas to plan around:

1. **Every parse entry point takes `&mut`** — simd-json unescapes in place. You must
   own the input bytes: parse from a `&mut [u8]` you can mutate (a `Vec<u8>` buffer
   you reuse, or a per-request copy). Borrowed `&str`/`&[u8]` straight off a static
   or shared buffer is not an option without copying first. `from_str` is `unsafe` and
   takes `&mut str`.
2. **Own DOM types, not `serde_json::Value`**: it ships `BorrowedValue` /
   `OwnedValue` / `Tape`. Type-level drop-in it is not; the serde derive path for
   typed structs is the least invasive route (the default `serde_impl` feature).
3. **`prelude::*` import is needed** for the ergonomic API surface.
4. **f64 numbers are not `Eq`** — enable the `ordered-float` feature if map keys or
   equality over numbers matter to you.
5. **Allocator-sensitive**: the README suggests snmalloc, mimalloc, or jemalloc over the
   system default. If you're already on a global allocator, keep it; if not, measure
   before adding one.
6. **Hot-loop reuse**: hold one `simd_json::Buffers` and call
   `simd_json::serde::from_slice_with_buffers(&mut bytes, &mut buffers)` or
   `simd_json::to_tape_with_buffers(&mut bytes, &mut buffers)` instead of allocating per
   call (both compiled and ran on 0.19.0). `fill_tape` also reuses the `Tape`.
7. **Perf features to evaluate**: `known-key` (ahash-based hashing), `big-int-as-float`,
   `approx-number-parsing` — each trades exactness or assumptions for speed; enable
   only with a benchmark in hand.
8. **Verify which kernel ran**: `Deserializer::algorithm()` is a public associated
   function — on a stray machine it will tell you whether you got NEON / AVX2 / SSE4.2 /
   native.
9. **0.18 → 0.19**: the `value-no-dup-keys` feature is gone; `fill_tape_padded` and
   `from_tape` were added. No other change to the public functions in `src/lib.rs` or
   `src/serde.rs`.

## sonic-rs (0.5.10, 2026-09-11; 8.52M / 3.67M DL)

The good part: **near drop-in for serde_json** — serde derive support, a `json!`
macro, and a vendor migration doc. The `lazyvalue` API (`to_lazyvalue`,
`get_from_str`, `get_many`) gives pointer-style partial access without building a
DOM — its most distinctive perf feature.

The binding constraint: **compile-time SIMD**. `src/util/arch/mod.rs` is one `cfg_if`:
x86_64 kernels require `pclmulqdq`+`avx2`+`sse2` **all compiled in** (PCLMULQDQ
prefix_xor, AVX2+SSSE3-pshufb whitespace bitmaps), else the fallback; aarch64 uses NEON
(prefix_xor deliberately avoids PMULL); sonic-simd's 256-bit level needs compile-time
avx2, and 512-bit needs the opt-in `avx512` feature. There is **no
`is_x86_feature_detected` anywhere**.

Consequences you must state to the user:

1. **On x86_64, without the flags you silently get the slow path** — a default
   `x86_64-unknown-linux-gnu` build compiles the fallback bit-scanning module (verified
   from the cfg chain), and `sonic-simd` emulates 256-bit vectors over SSE2. No warning
   is emitted. On aarch64, NEON is baseline and needs no flag.
2. **A native-built binary is unusable elsewhere.** If the binary ships to other
   machines, sonic-rs's advertised x86_64 performance needs a deployment floor you
   control. Other compile-time crates exist (see the offenders table in SKILL.md), but
   for JSON this trade is unique to sonic-rs: simd-json dispatches at runtime.
3. **`-C target-cpu=x86-64-v3` does not engage the kernels.** v3 and v4 lack
   `pclmulqdq` (checked with `rustc --print cfg`), so the cfg falls through to the
   fallback. Use `-C target-cpu=x86-64-v3 -C target-feature=+pclmulqdq` or
   `-C target-cpu=haswell`. Flag mechanics belong to **rust-simd-kernels**.
4. The unsafe `*_unchecked` APIs skip UTF-8 validation — a correctness/robustness
   trade, not a free win; validate input provenance before using them.

## Migration checklist

1. **Capture a payload corpus** from production-shaped traffic (sizes, string
   density, nesting, number density — simd-json and sonic-rs win by different
   margins on different shapes).
2. **criterion A/B** serde_json vs candidate(s) on that corpus, release profile.
   Measurement hygiene from **rust-superopt** applies.
3. For simd-json: inventory every `serde_json::Value` touchpoint (the type swap
   ripples); decide the `&mut` buffer strategy; evaluate `ordered-float`; set up
   `*_with_buffers` reuse in the hot loop; consider the allocator.
4. For sonic-rs: confirm you control build flags for every binary that ships;
   configure `-C target-cpu=native` (or `-C target-cpu=x86-64-v3 -C
   target-feature=+pclmulqdq`) in `.cargo/config.toml`, not per-command. There is no
   runtime introspection equivalent to simd-json's `algorithm()`, so check the build:
   `rustc --print cfg` with your flags must list `avx2`, `pclmulqdq`, and `sse2`.
5. **Parity-test** against serde_json as the oracle: empty documents, tiny
   documents, adversarial escapes, deeply nested arrays, numbers at the f64
   precision boundary, invalid UTF-8 (especially if touching `*_unchecked`).
6. Keep serde_json as a dev-dependency for the oracle tests even after the swap.

## jiter footnote

jiter (0.18.0, 2026-10-23; 25.4M / 5.16M DL; MSRV 1.88; used by pydantic) **does** carry
SIMD — baseline compile-time SSE2/NEON in `src/simd/`, no runtime dispatch, no AVX2 (a
source TODO only floats the idea), not advertised in its README. Correct premise: it is
fast and SIMD-accelerated but width-capped; when the ask is "AVX2 JSON kernels", the
picks remain simd-json / sonic-rs.
