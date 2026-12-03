---
name: rust-string-perf
description: Choose Rust string representations including boxed and reference-counted strings, ArcStr, CompactString, SmolStr, EcoString, and Cow. Covers interning with lasso or ustr, case conversion, handle sizes, allocation counting, and small-string heap paths.
---

# Rust String Performance

String types cost on four layers: handle bytes in structs, allocator round-trips, map-key hashing/equality, and parse/serialize copies.

## Routing

- General struct layout/padding, niches, container choice, profiling/PGO -> `rust-superopt`
- SIMD text/JSON/search crates (`simd-json`, `stringzilla`) -> `rust-simd-crates`
- Hand-written SIMD kernels (UTF-8/case) -> `rust-simd-kernels`
- Threading, false sharing, caches, concurrent maps -> `rust-parallel-cache`
- Compact sets/maps, rank/select, tries -> `rust-succinct-structures`

## Step 0: Count Allocations Before Timing

Nanosecond microbenchmarks flip between inline and heap paths; **count allocations first** using a `#[global_allocator]` wrapper (`references/string-types.md`).
- **7-byte non-static strings (100,000 items)**: `String`/`Box<str>`/`Arc<str>`/`ArcStr` = **100,001 allocs** vs `CompactString`/`SmolStr`/`EcoString`/`SmartString` = **1** (backing `Vec` only).
- **40-byte strings**: every SSO type reverts to **100,001 allocs**.
- **`ustr` caveat**: its bump arena calls `System` directly, bypassing `#[global_allocator]`—check `ustr::total_allocated()` or process RSS instead.

```rust
// Non-static census: literals let CompactString/ArcStr skip allocation
let inputs: Vec<String> = (0..100_000).map(|i| format!("{:07}", i % 3)).collect();
let v: Vec<CompactString> = inputs.iter().map(|s| CompactString::new(s)).collect(); // 1 alloc
```

## String-Type Decision Tree

Climb rungs only with a measured reason (`references/string-types.md` has full layout/timing tables; all timings and layouts vary by target, `rustc`, allocator, and crate version):

| Rung | Type | Use when | Avoid when |
|---|---|---|---|
| 0 | `[u8; N]` / `enum` / newtype ID | Fixed-width or closed-domain values (zero heap) | Arbitrary variable-length text |
|---|---|---|---|
| 1 | `String` | Default owned/mutable string (24-B handle, capacity slack) | — |
| 2 | `Box<str>` | Frozen/write-once fields, map keys (16-B handle, exact `len` heap block) | You still need to append/mutate |
| 3 | `Arc<str>` / `ArcStr` | Long-lived immutable value shared across owners (`ArcStr`: compact handle, 0-alloc literals) | Short-lived/single-owner; compare heap-backed clone costs on your target |
| 4 | `Cow<'_, str>` | Literal-heavy paths (borrow literal arm, own computed arm) | Owned arm dominates anyway |
| 5 | SSO (`CompactString` / `SmolStr` / `EcoString`) | Profiler shows allocation-rate pain on **short** strings fitting inline | Strings often exceed the inline limit; measure the heap path |
| 6 | Interner (`lasso` / `ustr`) | Bounded vocabulary, few uniques, many copies (4-B `Spur` / 8-B `Ustr`) | Unbounded/untrusted input (`ustr` never frees), or before profiling |

### Ownership & `Cow` Discipline

- Struct fields: `String` (or `Box<str>` if frozen); params: `&str`; returns: `String` unless derived from an arg without mutation (then `&str`).
- Borrowing trades allocations for input residency: in 1,000-record `serde_json` parsing, fully-borrowed `&str` had 13 allocs / 293.4 KB peak (whole input pinned) vs owned `String` 2017 allocs / 82.7 KB vs `SmartString` 19 allocs / 73.8 KB.
- Byte buffers: avoid `Arc<Vec<u8>>` (two allocs, two dependent loads); use `Arc::<[u8]>::from(vec)`.
- Look up canonical keys through a borrowed `&str`; allocate an owned key on insertion, not for every lookup. For mixed-case protocol input use a borrowed fast path when already canonical or compare known tokens with `eq_ignore_ascii_case`. Normalize a moved `String` in place with `make_ascii_lowercase` when byte semantics allow it.

```rust
// Frozen struct fields: drop capacity word & heap slack
struct Entry { host: Box<str>, raw: Arc<[u8]> }

// Literal-heavy return: 0 allocs on static arm
fn label(code: u16) -> Cow<'static, str> {
    if code == 200 { Cow::Borrowed("OK") } else { Cow::Owned(format!("HTTP {code}")) }
}
```

## Interning Poles: `lasso` vs `ustr`

- **`lasso` (scoped, staged)**: `Rodeo` (single-threaded) or `ThreadedRodeo` (`multi-threaded` feature) while building, then **freeze** into `RodeoReader` (str<->key) or `RodeoResolver` (key->str, smallest). Keys: 4-B `Spur` (`MiniSpur` 2 B, `MicroSpur` 1 B). Enable `ahasher` (~1.7x faster interning); freeze before wide fan-out to avoid `ThreadedRodeo` contention.
- **`ustr` (global, never freed)**: 8-B `Copy` handle, precomputed hash (`UstrMap` skips rehashing), NUL-terminated for FFI. First `ustr()` call allocates 64 bins (128 allocs, 8.4 MB zeroed tables + 4 MiB arena). **DoS hazard**: never intern untrusted input—use `existing_ustr()`.
- Keep fixed protocol vocabularies in enums, static tables or a frozen interner. Handle unknown values per the wire contract; arbitrary allowed values should not grow a global interner. In tests, send repeated known tokens, long inputs and many unique untrusted values and check memory and acceptance behavior.

## Case Conversion

- `to_lowercase()` has an autovectorized 16-byte ASCII prefix pass (`convert_while_ascii`) and falls back at the first non-ASCII byte.
- `to_ascii_lowercase()` stays fast on non-ASCII only because it ignores non-ASCII (`"ÄB".to_ascii_lowercase()` -> `"Äb"`). **Pick by semantics**: ASCII methods for protocol tokens/headers, `to_lowercase()` for user text.
- For Unicode lowercasing, use the string operation when context matters (e.g. Greek final sigma). Lowercasing is not a substitute for an explicit Unicode case-folding or locale-aware contract.
- Case-insensitive equality: `a.eq_ignore_ascii_case(b)` makes **0 allocs** (vs 2 for `a.to_lowercase() == b.to_lowercase()`) and returns immediately on length mismatch.

## Negative Results & Traps

Timings below are reference points that vary by target, `rustc`, allocator, and crate version:

- **Short-string benchmarks**: derive byte-length buckets and hit/miss mix from the target workload. Include canonical borrowed hits, owned updates, misses, and lengths below, at, and above inline capacity. Measure from the request's real ownership boundary with non-static inputs. Exclude fixture creation, count allocation/reallocation calls and allocated bytes, and record both handle size/alignment and retained heap. Compare untrusted high-cardinality traffic under the actual admission limits.
- **`Option<EcoString>` is 24 B, NOT niche-optimized** (grows from 16 B). `Option<CompactString>` keeps 24 B; `Option<SmartString>` grows to 32 B.
- **Equality speed barely depends on string type**: ~1.9 ns up to 64 B across `String`, `Box<str>`, `Arc<str>`, `CompactString`, `EcoString`.
- **`CompactString` literal trap**: use `CompactString::const_new("...")` for `&'static str` (0 allocs regardless of length); `CompactString::new` copies into inline/heap.
- **`String::into_boxed_str()`**: discards excess capacity and may reallocate if there is slack. `Box::<str>::from(&str)` copies a borrowed string into one owned allocation for a nonempty value.
- **`ArcStr` vs `Arc<str>`**: compare handle size, static literal usage and heap-backed clone cost for your actual target.

## Reference Files

| File | Read when |
|---|---|
| `references/string-types.md` | Handle/`Option`/inline sizes, `compact_str` discriminant, rosetta-rs timings, allocation-census harness |
