# String types — the layout zoo, measured costs, interning poles

Depth file for `rust-string-perf`. Every fact here carries its provenance
label; see the parent SKILL.md for the label legend and crate versions.

## The layout zoo — verified handle sizes

Handle, `Option<T>` and inline capacity are measured [local]. Clone costs are
[3p], at lengths 1–64 B unless noted.

| Type | Handle | `Option<T>` | Inline capacity | Clone cost [3p] | Notes |
|---|---|---|---|---|---|
| `String` | 24 B | 24 B | 0 | 18–19 ns, 24 ns at 500 B | ptr + len + capacity word; growth slack on the heap block |
| `&str` | 16 B (fat pointer) | 16 B | — | — | borrow, never own |
| `Box<str>` | 16 B | 16 B | 0 | 15 ns, 19 ns at 500 B (deep copy) | heap block is **exactly `len` bytes** |
| `Arc<str>` | 16 B | 16 B | 0 | 10.8 ns at any length | immutable share |
| `ArcStr` | **8 B** | 8 B | 0 | 15.3 ns non-literal; literal skips the refcount | 0.5 ns on the empty string, the one static case the chart has |
| `CompactString` | 24 B | **24 B — niche preserved** | **24 B** | **0.6 ns inline**, 19–25 ns heap | discriminant design below |
| `SmolStr` | 24 B | 24 B | 23 B | not in the suite; O(1) per the crate's description | inline and heap both 24-B handles |
| `EcoString` | **16 B** | **24 B — NOT niche-optimized** | 15 B | **0.5 ns inline**, 10.8 ns heap (refcount) | contradicts rosetta's table; measurement wins |
| `SmartString` (`LazyCompact`) | 24 B | **32 B** | 23 B | 3.5 ns inline, 21–27 ns heap | clone data is 1.0.1; sizes are 2.0.0 |
| `Ustr` | 8 B | 8 B | — | `Copy` | global interned cache |
| `lasso::Spur` | **4 B** | 4 B | — | `Copy` | interner key into a `Rodeo`; `MiniSpur` 2 B, `MicroSpur` 1 B, `LargeSpur` 8 B |

Reading the table:

- Handles 16 B and below (`Box<str>`, `Arc<str>`, `EcoString`, `ArcStr`,
  `Ustr`, `Spur`) shrink every struct, Vec, and map that stores them. At
  Cloudflare's DNS-cache scale, replacing 8 `Vec`/`String` fields with
  `Box<[T]>`/`Box<str>` saved **64 B/entry — >15 TB across a >250-billion-entry
  fleet**. The full five-change rework cut entries 953→420 B in benchmarks and
  lifted insert throughput +43% while lookup latency fell 19% [vendor].
- `Option` size is part of the selection: `Option<CompactString>` stays
  24 B (real niche) while `Option<EcoString>` grows to 24 B and
  `Option<SmartString>` to 32 B. Check both columns before committing.
- `Option<String>` is 24 B because `String` *has* a niche. `Option<&str>` is
  16 B because the pointer is non-null.

## compact_str's discriminant design

The [README](https://github.com/ParkMyCar/compact_str) is the design doc
[author], checked against the 0.10.0 source. The scheme that buys 24 inline
bytes out of a 24-B handle:

- The **last byte of a UTF-8 string is always in [0, 192)**, so that byte can
  double as a tag. A value in [0, 191] means 24 inline bytes.
- Bytes **[192, 215]** encode an **inline length of 0–23**; **216** marks the
  **heap** variant; **217** marks **`&'static str`** — `const_new` never copies
  a literal [local, 0 allocations].
- The heap variant packs capacity into 7 bytes on 64-bit, so that `From<String>`
  **reuses the String's buffer** instead of re-allocating; a String that fits
  inline is inlined instead [local, same pointer at 100 B].
- `clone` of an inline or static value is a plain 24-byte `ptr::read` [source],
  which is why it measures ~0.6 ns [3p]. Creating an inline string uses a ladder
  of overlapping fixed-width copies to avoid an out-of-line `memcpy` [source].

## Measured construction / clone / equality

rosetta-rs 2026-03-09 run [3p]. Its samples are 0, 1, 8, 15, 16, 22, 23, 24, 25,
64 and 500 bytes:

| Operation | `String` | `CompactString` inline / heap | `EcoString` inline / heap | smartstring inline / heap |
|---|---|---|---|---|
| Create from `&str` (1–64 B) | 14–15 ns | 6–7 / 16 ns | 6–7 / 23 ns | 12 / 33 ns |
| Clone (1–64 B) | 18–19 ns | 0.6 / 19–21 ns | 0.5 / 10.8 ns | 3.5 / 21–22 ns |

- The inline win exists only while strings fit inline: ≈2× on create. On create,
  the heap path of every SSO type here is slower than `String`.
- **Equality**: ~1.9 ns up to 64 B and ~6–6.6 ns at 500 B for `String`,
  `Box<str>`, `Arc<str>`, `CompactString` and `EcoString` — switching among them
  does not change compare-heavy code. The bench compares a value with itself, so
  `ArcStr`'s 0.3 ns is its pointer-identity check [source], not a compare.
- **Share-vs-handle**: `Arc<str>` clone 10.8 ns vs `ArcStr` non-literal clone
  15.3 ns. Choose `ArcStr` for the 8-B handle or for literals, not for clone speed
  on computed strings.
- **smartstring**: heap create ~33 ns — 2.3× `String`; the `access` chart skips it
  "due to how slow it is" [3p, 1.0.1]. 2.0.0 (2026-11-01) is not in this data.

## The allocation census — the decisive measurement

Workload: 100,000 strings with three distinct values, built from non-static
sources and kept alive in a pre-sized Vec [local]:

| Type | 7 bytes | 40 bytes |
|---|---|---|
| `String` / `Box<str>` / `Arc<str>` / `ArcStr` | **100,001** | 100,001 |
| `CompactString` / `SmolStr` / `EcoString` / `SmartString` | **1** (just the backing Vec) | 100,001 |
| `Ustr`, after the cache exists | 1 | 1 |

`Ustr`'s 1 means less than it looks. Its bump arena comes straight from `System`
[source, `bumpalloc.rs`], so a counting `#[global_allocator]` cannot see it: 100,000
*unique* seven-byte strings also read 1, while `ustr::total_allocated()` reports
2.4 MB and RSS grows 11 MB [local]. Read `total_allocated()` or RSS for any
`ustr` run. The first `ustr()` call alone costs 128 allocations and 8.4 MB of
zeroed tables, on top of a 4 MiB arena [local, source].

The census, compiled and run [local]. It needs `compact_str` as a dependency:

```rust
use std::alloc::{GlobalAlloc, Layout, System};
use std::sync::atomic::{AtomicUsize, Ordering::Relaxed};

struct Counting;
static ALLOCS: AtomicUsize = AtomicUsize::new(0);

unsafe impl GlobalAlloc for Counting {
    unsafe fn alloc(&self, l: Layout) -> *mut u8 {
        ALLOCS.fetch_add(1, Relaxed);
        unsafe { System.alloc(l) }
    }
    unsafe fn dealloc(&self, p: *mut u8, l: Layout) {
        unsafe { System.dealloc(p, l) }
    }
    unsafe fn realloc(&self, p: *mut u8, l: Layout, n: usize) -> *mut u8 {
        ALLOCS.fetch_add(1, Relaxed);
        unsafe { System.realloc(p, l, n) }
    }
}

#[global_allocator]
static A: Counting = Counting;

fn census<T>(label: &str, inputs: &[String], mut make: impl FnMut(&str) -> T) {
    let before = ALLOCS.load(Relaxed);
    let mut kept: Vec<T> = Vec::with_capacity(inputs.len());
    for s in inputs {
        kept.push(make(s));
    }
    println!("{label}: {}", ALLOCS.load(Relaxed) - before);
    std::hint::black_box(&kept);
}

fn main() {
    // Non-static sources: a literal would let some types skip the copy.
    let inputs: Vec<String> = (0..100_000).map(|i| format!("{:07}", i % 3)).collect();
    census("String", &inputs, |s| String::from(s)); // 100001
    census("CompactString", &inputs, |s| compact_str::CompactString::new(s)); // 1
}
```

The [fasterthanli.me post](https://fasterthanli.me/articles/small-strings-in-rust)
(2020) is the canonical demonstration, parsing 1,000 serde_json records:

| Strategy | Allocations | Peak memory |
|---|---|---|
| Fully-borrowed (`&str` zero-copy) | 13 | **293.4 KB** (whole input resident) |
| Owned streaming `String` | 2017 | 82.7 KB |
| `SmolStr` | 23 | 73.9 KB |
| `SmartString` | 19 | **73.8 KB — best overall** |

Borrowing cuts allocations but pins the entire input in memory; owning
streams at an allocation-rate price. Pick per workload by writing down this
ledger — never by ns/iter, which flips between the inline and heap paths.

## Interning poles — lasso vs ustr

### lasso — scoped, staged lifecycle [author]

- Lifecycle: `Rodeo` (single-threaded) or `ThreadedRodeo` (contended creation,
  needs the `multi-threaded` feature) while interning, then **freeze** into
  `RodeoReader` (str↔key) or `RodeoResolver` (key→str, least memory). Both frozen
  forms are read-only and contention-free. Plan the stage transition as part of
  the design.
- Keys are 4-byte `Spur` handles [local] by default; `MiniSpur` and `MicroSpur` go
  to 2 and 1 B if the vocabulary fits. Interned strings are stored once in the
  Rodeo.
- `ahash` (the `ahasher` feature) instead of the std hasher is worth **1.7×** on
  `Rodeo::get_or_intern`, 57.4 → 33.7 µs [author].
- **Freeze before serving wide fan-out.** With the std hasher on a filled table,
  `ThreadedRodeo::get_or_intern` goes from 103 µs at 1 thread to **441 µs at 24**;
  `RodeoReader::get` goes from 56 µs to **105 µs** [author].
- Those benches are rustc 1.44.1 on a Ryzen 9 3900X under Windows 10, from the
  [lasso README](https://github.com/Kixiron/lasso), and were never independently
  reproduced. Use the ratios.

### ustr — global, never freed [author]

- 8-byte handle into a **process-global cache that is never freed**.
- **Precomputed hash**: every entry stores its hash, so `UstrMap` skips
  rehashing on lookup — the hashmap-key win.
- **NUL-terminated** internally (`as_char_ptr`, `as_cstr`) — cheap FFI handoff
  [local].
- Wins with **few uniques + many copies**. Each entry costs a 16-B header (hash,
  length) plus the bytes and a NUL, padded to 8 B [source].
- **Hazard**: interning untrusted input grows the cache without bound
  (memory-DoS). Look up with `existing_ustr`, which returns `None` for unknown
  strings [local] — never intern attacker-controlled strings.

### When to intern at all

rosetta-rs's suggestions, in order: generally `String`; `Cow<'static, str>` for
mostly literals; and if a profiler says strings are the problem, try crates under
the profiler, and "for short-lived programs, look into string interning" [3p].
Interning is the last rung of the decision tree, not a first. Long-running
processes need a bounded vocabulary as well, since `ustr` never frees.

## Handle sizes and the sibling byte-buffer rule

- A `String`'s heap block can be capacity-sized: 33 pushes leave capacity 64.
  `Box::<str>::from(&str)` allocates exactly `len` bytes, and
  `String::into_boxed_str` reallocates down to `len` once [local].
- For strings that shade into buffers, **avoid `Arc<Vec<u8>>`**: two allocations,
  two dependent loads. `Arc::<[u8]>::from(vec)` gives one allocation and one load,
  at the cost of one copy of the bytes when converting; `into_boxed_slice` first
  adds nothing [local, allocation counts].

## Known traps

- **`Option<EcoString>` is 24 B**; rosetta's table claims niche-optimization.
  The measurement wins [local, ecow 0.3.1].
- **`to_ascii_lowercase` is not faster than `to_lowercase` on pure ASCII**
  (21.2 vs 26.1 GiB/s), and is 33–75× faster on everything else only because it
  leaves non-ASCII bytes alone [author, casefold README].
- **A counting allocator is blind to arenas that call `System` directly**, such
  as `ustr`'s. Cross-check any surprisingly low census with RSS.
- **lasso's benches are 2020-era author numbers**, never independently
  reproduced.
- **smartstring and compact_str have moved on since the rosetta-rs run**: 2.0.0
  and 0.10.0 are not in that data.
