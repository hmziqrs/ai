# String types — layout zoo, timings, allocation census

## Layout Zoo (64-bit; varies by `rustc` & crate version)

| Type | Handle | `Option<T>` | Inline cap | Clone (1–64 B) | Notes |
|---|---|---|---|---|---|
| `String` | 24 B | 24 B | 0 | 18–19 ns (24 ns @ 500 B) | ptr + len + cap; heap slack |
| `&str` | 16 B | 16 B | — | — | non-null ptr + len |
| `Box<str>` | 16 B | 16 B | 0 | 15 ns (deep copy) | heap block is **exact `len` bytes** |
| `Arc<str>` | 16 B | 16 B | 0 | 10.8 ns (any len) | immutable refcounted share |
| `ArcStr` | **8 B** | 8 B | 0 | 15.3 ns heap / 0-alloc literal | single ptr; literals skip refcount |
| `CompactString` | 24 B | **24 B (niche)** | **24 B** | **0.6 ns** inline / 19–25 ns heap | `From<String>` reuses buffer |
| `SmolStr` | 24 B | 24 B | 23 B | O(1) heap (Arc) | inline & heap both 24-B handle |
| `EcoString` | **16 B** | **24 B (no niche)** | 15 B | **0.5 ns** inline / 10.8 ns heap | refcounted heap |
| `SmartString` | 24 B | **32 B** | 23 B | 3.5 ns inline / 21–22 ns heap | `LazyCompact`; slow heap path |
| `Ustr` | 8 B | 8 B | — | `Copy` | global cache, precomputed hash, NUL |
| `lasso::Spur` | **4 B** | 4 B | — | `Copy` | `MiniSpur` 2 B, `MicroSpur` 1 B |

### `compact_str` Discriminant Trick (24 B handle -> 24 B inline)
- Last byte of valid UTF-8 is always `< 192`, so `[0..=191]` in byte 23 encodes 24 inline bytes directly.
- `[192..=215]` = inline length `0..=23`; `216` = heap (7-byte packed capacity); `217` = `&'static str` (`const_new` = 0 allocs).
- `From<String>` reuses the `String` heap buffer when `len > 24`, or inlines when `len <= 24`.

## Rosetta-rs Timings (1–64 B; target-, `rustc`-, allocator-, and crate-version-dependent)

| Operation | `String` | `CompactString` (inline / heap) | `EcoString` (inline / heap) | `SmartString` (inline / heap) |
|---|---|---|---|---|
| Create from `&str` | 14–15 ns | 6–7 ns / 16 ns | 6–7 ns / 23 ns | 12 ns / 33 ns |
| Clone | 18–19 ns | 0.6 ns / 19–21 ns | 0.5 ns / 10.8 ns | 3.5 ns / 21–22 ns |

Equality up to 64 B is ~1.9 ns across `String`, `Box<str>`, `Arc<str>`, `CompactString`, `EcoString`.

## Allocation Census Harness

Count allocations before timing:

```rust
use std::alloc::{GlobalAlloc, Layout, System};
use std::sync::atomic::{AtomicUsize, Ordering::Relaxed};

struct Counting;
static ALLOCS: AtomicUsize = AtomicUsize::new(0);
unsafe impl GlobalAlloc for Counting {
    unsafe fn alloc(&self, l: Layout) -> *mut u8 { ALLOCS.fetch_add(1, Relaxed); unsafe { System.alloc(l) } }
    unsafe fn dealloc(&self, p: *mut u8, l: Layout) { unsafe { System.dealloc(p, l) } }
    unsafe fn realloc(&self, p: *mut u8, l: Layout, n: usize) -> *mut u8 {
        ALLOCS.fetch_add(1, Relaxed); unsafe { System.realloc(p, l, n) }
    }
}
#[global_allocator] static A: Counting = Counting;
```

## Interning Knobs & Traps

- **`lasso`**: `Rodeo` / `ThreadedRodeo` (`multi-threaded` feature) -> `.into_reader()` (`RodeoReader`) or `.into_resolver()` (`RodeoResolver`). Use `ahasher` feature (~1.7x faster `get_or_intern`). Freeze before multi-thread read fan-out.
- **`ustr`**: `existing_ustr(s)` for untrusted lookups (returns `None`, avoids unbounded cache growth). Check `ustr::total_allocated()` / RSS, not `#[global_allocator]`.
- **Buffer rule**: `String::into_boxed_str()` shrinks capacity slack to `len` once; `Arc::<[u8]>::from(vec)` avoids `Arc<Vec<u8>>`'s double indirection.
