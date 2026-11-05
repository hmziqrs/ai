---
name: rust-string-perf
description: String-type selection, interning, and case/Cow discipline for Rust. Use when the user says "String vs Box<str> vs Arc<str>", "which string type", "CompactString vs SmolStr vs EcoString", "small-string optimization"/SSO, "strings are bloating my struct", "intern these strings", "lasso vs ustr", "Cow<str> vs String", "strings allocate too much", "to_lowercase vs to_ascii_lowercase" or any case-conversion speed question, or asks how to count string allocations. Does NOT fire on general struct layout/niches/containers or profiling triage with no string lever (rust-superopt), swapping in SIMD text crates (rust-simd-crates), hand-writing vector kernels (rust-simd-kernels), threading/false sharing/caches (rust-parallel-cache), service architecture and wire formats (rust-fast-architecture, rust-service-comms), bitmap/rank-select/succinct structures (rust-succinct-structures), or durable storage engines (rust-embedded-storage).
---

# Rust String Performance — type choice, interning, case & Cow

A string type costs on four layers at once: handle bytes inside every struct
that stores it, one allocator round-trip per construction, hash/equality work
when it is a map key, and copy traffic through parse and serialize paths.
Picking the type is therefore its own lever — this skill owns that choice and
the discipline for measuring it. Every number below is measured or labeled;
the full tables live in `references/string-types.md`.

## Scope and routing

This skill owns **string type selection** (String / Box<str> / Arc<str> /
ArcStr / SSO types / interners), **Cow and borrow-vs-own discipline** for
strings, and **case-conversion performance**.

Hand off instead of covering here:

| If the ask is… | Route to |
|---|---|
| "Make this faster" with no lever chosen; general struct layout/padding, niches, container choice; benchmark discipline | `rust-superopt` |
| Swap in an accelerated crate (SIMD JSON/hashing/search — `simd-json`, `stringzilla`, …) | `rust-simd-crates` |
| "Why didn't my loop vectorize"; hand-writing SIMD kernels (incl. UTF-8/case kernels) | `rust-simd-kernels` |
| Threading, false sharing, caches, concurrent maps | `rust-parallel-cache` |
| Service architecture, wire formats, HTTP/RPC stacks | `rust-fast-architecture` / `rust-service-comms` |
| Compact sets/maps, rank/select, Elias-Fano, tries | `rust-succinct-structures` |
| Embedded key-value/log storage engines | `rust-embedded-storage` |

The boundary with `rust-superopt`: that skill's type-size rung owns general
layout engineering. Strings cross enough layers at once — handle size,
allocator rate, hashmap keys, parsing — that they carry their own measured
decision tree, which is this skill.

## Provenance labels used throughout

- **[local]** — measured on Apple M3 Max, rustc 1.99.1, 2026-11-05: `size_of`
  and allocation counts, which do not vary between runs. Crates: compact_str
  0.10.0, smol_str 0.3.7, ecow 0.3.1, arcstr 1.2.0, ustr 1.1.0, lasso 0.7.3,
  smartstring 2.0.0.
- **[3p]** — the [rosetta-rs string benchmarks](https://github.com/rosetta-rs/string-rosetta-rs),
  2026-03-09 run (compact_str 0.9.0, ecow 0.2.6, arcstr 1.2.0, smartstring
  1.0.1), values decoded from the published SVG chart geometry. Host not
  stated, so compare within the chart only. `SmolStr` is not in this suite; the
  README says it was removed in favor of `ecow`.
- **[author]** — crate-author-reported, not independently reproduced. lasso's
  benches are 2020-era (rustc 1.44.1, Ryzen 9 3900X).
- **[vendor]** — production numbers reported by the operating vendor
  ([Cloudflare's 1.1.1.1 DNS cache rework](https://blog.cloudflare.com/dns-cache-memory-optimization-1111/)).
- **[source]** — read in the crate or standard library source at the versions
  above.

When a crate's documentation table and a measurement disagree, **the
measurement wins** — that is how `Option<EcoString>` was settled (see Negative
results).

## Step 0 — count allocations, not nanoseconds

The entry move for every string question: **count allocations before timing
anything**. Nanosecond benches of string types flip with input length (inline
vs heap path — see negative results below); allocation counts do not vary
between runs and predict the allocator-rate cost. The working example is
[fasterthanli.me's "Small strings in Rust"](https://fasterthanli.me/articles/small-strings-in-rust)
(2020), which records every allocation event and peak memory for each string
type, and says of its own timing section that microbenchmarks lie.

The reference census to reproduce: 100,000 seven-byte strings built from
non-static sources — **100,001 allocations** with `String`/`Box<str>`/`Arc<str>`/
`ArcStr` vs **1** (just the backing Vec) with `CompactString`/`SmolStr`/
`EcoString`/`SmartString` [local]. At 40 bytes every type reverts to 100,001,
and `ustr` reads 1 — but a counting allocator cannot see `ustr`'s arena, so that
1 is not a memory claim. A runnable census and the serde_json
borrowed-vs-owned ledger: `references/string-types.md`.

## The string-type decision tree

Climb rungs only with a measured reason. Each rung below carries its
evidence; sizes and clone costs for every type are in the layout zoo table
(`references/string-types.md`).

| Rung | Take it when | Measured reason | Don't when |
|---|---|---|---|
| **1. `String`** | Default. Owns and mutates. | — (baseline: 24-B handle, ~14–15 ns construct, 18–24 ns clone [3p]) | — |
| **2. `Box<str>`** | Map keys, frozen/write-once fields | 16-B handle (drops the capacity word); heap block is exactly `len` bytes — no capacity slack [local]. Cloudflare's `Vec`/`String` → `Box<[T]>`/`Box<str>` on 8 write-once fields: **64 B/entry saved, >15 TB fleet-wide**; the whole five-change rework took entries 953→420 B and +43% insert throughput in their benchmarks [vendor] | You still need to append/mutate |
| **3. `Arc<str>` / `ArcStr`** | One immutable value, many sharers, long-lived | `Arc<str>` clone ~11 ns regardless of length [3p]. `ArcStr` has an 8-B handle and a literal clone skips the refcount [source, 0 allocations local], but a non-literal clone was ~15 ns, slower than `Arc<str>` [3p] | Short-lived or single-owner (Rc/move beats Arc; see `rust-superopt` for the share-vs-clone crossover) |
| **4. `Cow<'_, str>`** | Literal-heavy paths: borrow the literal arm, own the computed arm | Zero allocations on the borrowed arm; rosetta-rs suggests `Cow<'static, str>` when you deal mostly with literals | The owned arm dominates anyway |
| **5. SSO type** (`CompactString`/`SmolStr`/`EcoString`) | After profiling shows allocation-rate pain on **short** strings that fit inline | 100,001 → 1 allocations in the census above [local]; inline construct ≈2× faster than `String`, ~6–7 vs ~14–15 ns (`CompactString`, `EcoString`) [3p] | Strings regularly exceed inline capacity: the SSO **heap path is *slower* than `String`** (~16 ns `CompactString`, ~23 ns `EcoString`, vs ~14 ns [3p]) and the census advantage vanishes at 40 B [local] |
| **6. Interner** (`lasso`/`ustr`) | Few uniques, many copies, bounded vocabulary | 4-B (lasso `Spur`) or 8-B (`Ustr`) handles replace whole strings [local]; `UstrMap` skips rehashing (precomputed hash) [source] | Unbounded/untrusted vocabularies (ustr cache grows forever), or you have not profiled yet — interning is a last rung, not a first |

### Ownership / Cow discipline

- [Klabnik's rule](https://steveklabnik.com/writing/when-should-i-use-string-vs-str/):
  `String` in structs, `&str` in parameters, `String` return type — **unless
  the return value is derived from an argument and not mutated by the body**,
  then return `&str`.
- `Cow<'_, str>` where either arm is real: measured extreme from serde_json
  parsing of 1,000 records — fully-borrowed = **13 allocs but 293.4 KB peak**
  (whole input resident) vs owned streaming = 82.7 KB / 2017 allocs; a compact
  string type split the difference best at 73.8 KB / 19 allocs [author,
  fasterthanli.me 2020]. Borrowing trades allocations for residency — decide
  with the ledger, not intuition.

### Interning poles (digest)

- **`lasso` — scoped, staged lifecycle**: `Rodeo` (single-threaded) or
  `ThreadedRodeo` (`multi-threaded` feature) while interning, then freeze into
  `RodeoReader` (str↔key) or `RodeoResolver` (key→str only); 4-byte `Spur` keys;
  `ahash` worth 1.7× over the std hasher on `get_or_intern` [author, 2020-era].
  `ThreadedRodeo` slows under contention — `get_or_intern` 103 µs at 1 thread,
  441 µs at 24; a frozen `RodeoReader::get` stays at 105 µs at 24 threads
  [author, std hasher, filled table] — freeze early.
- **`ustr` — global, never freed**: 8-byte handle, precomputed hash
  (`UstrMap` skips rehashing), NUL-terminated for FFI. The first call sets up
  64 bins: 128 allocations and 8.4 MB of zeroed tables, plus 4 MiB of arena
  [local, source]. Untrusted input is a cache-growth/DoS hazard — look up with
  `existing_ustr`, never intern it.
- **The rule**: rosetta-rs's suggestion is to look into interning for
  short-lived programs, after a profiler says strings are the problem. A
  bounded vocabulary is the other safe case, because `ustr` never frees.

Full pole comparison and the census method: `references/string-types.md`.

## Case conversion

Folklore says reach for the `_ascii` variants for speed. On pure ASCII the gap is
small and its direction varies; on anything else they are a different operation.
Table numbers are from the
[casefold README](https://github.com/github/rust-gems/tree/main/crates/casefold)
[author, Apple M-series, criterion medians, 1.7–9 KB inputs]:

| Input | `to_lowercase` | `to_ascii_lowercase` | `chars().flat_map(char::to_lowercase)` |
|---|---|---|---|
| Pure ASCII | **26.1 GiB/s** | 21.2 GiB/s | 383 MiB/s (~70× slower) |
| CJK or symbols, nothing folds | 473–497 MiB/s | 22.9 GiB/s | 348–369 MiB/s |
| Text that folds | 287–492 MiB/s | 15.9–21.1 GiB/s | 205–269 MiB/s |

- On pure ASCII this machine disagrees with the table's order: `to_ascii_lowercase`
  ran about 1.5–1.7× faster across five runs (16.6–23.8 vs 11.2–14.2 GiB/s, 1.7–9 KB of
  mixed-case ASCII) [local, timing: rustc 1.99.1, M3 Max with other work running].
- `to_lowercase` has an autovectorized ASCII prefix pass over 16-byte chunks,
  which keeps it close to the ASCII variant on ASCII [source,
  `convert_while_ascii` in `alloc/src/str.rs`]. It leaves that pass at the first
  non-ASCII byte.
- `to_ascii_lowercase` stays fast on other text because it ignores it:
  `"ÄB".to_ascii_lowercase()` is `"Äb"`, not `"äb"` [local]. Pick by meaning.
  Protocol tokens and header names are ASCII by definition, so use the ASCII
  methods. User text needs `to_lowercase`.
- Never use `chars().flat_map(...)` as a "portable" substitute for an ASCII fold.
- Case-insensitive comparison: `eq_ignore_ascii_case` makes **0 allocations**;
  `a.to_lowercase() == b.to_lowercase()` makes **2** [local]. On equal-length
  strings that differ only by case it cost 3–27 ns for 7–256 B, vs 68–117 ns for
  lowercasing both, a 4–26× gap [local, timing: rustc 1.99.1, M3 Max with other work
  running]. Strings of different lengths return immediately [source].

## Negative results (as valid as the wins)

- **The SSO heap path is slower than `String`**: ~16 ns (`CompactString`) and
  ~23 ns (`EcoString`) vs ~14 ns [3p]. SSO types are an inline-capacity play, not
  a blanket upgrade.
- **smartstring's heap construct is ~33 ns** — 2.3× `String`; rosetta-rs also
  skips it in its `access` chart "due to how slow it is" [3p, smartstring 1.0.1].
  2.0.0 shipped on 2026-11-01 and is not in that data.
- **`Option<EcoString>` is 24 B, not niche-optimized** — rosetta's table claims a
  niche; the measurement (16-B `EcoString`, `Option` grows to 24) wins [local].
  `Option<CompactString>` does keep 24 B. `Option<SmartString>` grows to 32 B.
- **lasso's numbers are 2020-era author benches**, never independently
  reproduced.
- **Equality barely depends on the type**: ~1.9 ns up to 64 B for `String`,
  `Box<str>`, `Arc<str>`, `CompactString` and `EcoString` [3p]. `ArcStr` shows
  0.3 ns only because that bench compares a value with itself and `ArcStr` checks
  pointer identity first [source].

## Reference files

| File | Read when |
|---|---|
| `references/string-types.md` | You need the full layout zoo (verified `size_of` for every type incl. `Option` wrappers and inline capacities), compact_str's discriminant design, the rosetta-rs construction/clone/equality tables, the allocation-count census and how to run one, the lasso-vs-ustr interning poles, or the known traps |

## Sources

- rosetta-rs string benchmarks: https://github.com/rosetta-rs/string-rosetta-rs
- fasterthanli.me, "Small strings in Rust": https://fasterthanli.me/articles/small-strings-in-rust
- Steve Klabnik, "When should I use String vs &str?": https://steveklabnik.com/writing/when-should-i-use-string-vs-str/
- Cloudflare, "How we saved 100 terabytes of memory by optimizing 1.1.1.1's DNS cache": https://blog.cloudflare.com/dns-cache-memory-optimization-1111/
- casefold benchmarks: https://github.com/github/rust-gems/tree/main/crates/casefold
- Crates: https://github.com/ParkMyCar/compact_str, https://github.com/typst/ecow, https://github.com/rust-lang/rust-analyzer/tree/master/lib/smol_str, https://github.com/thomcc/arcstr, https://github.com/Kixiron/lasso, https://github.com/anderslanglands/ustr, https://codeberg.org/bodil/smartstring
