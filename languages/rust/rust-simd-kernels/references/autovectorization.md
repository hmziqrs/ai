# Autovectorization — diagnose, unblock, and verify (ladder rung 1)

Everything here answers two user questions: "why didn't this vectorize?" and
"check if this loop vectorizes". Measured facts below were re-verified on rustc
1.99.1 / LLVM 23.1.1 (2026-11-05), Apple M3 Max, opt-level 3 unless noted; x86_64
results are cross-compiled asm. Re-derive on your own target with the toolchain
recipes at the bottom — baselines differ per target (e.g. `dotprod` is in the
aarch64-apple-darwin baseline but not aarch64-unknown-linux-gnu). Quotes credited
to r/rust usernames come from the 2025 survey thread, which could not be re-fetched
in 2026-11, so treat them as reported.

## What actually vectorizes your code

rustc has **no vectorizer of its own** — LLVM's **loop-vectorize** and
**slp-vectorizer** passes do the work. Knowing which pass fires tells you which
shape to try:

- **loop-vectorize**: loops with a provable trip count and regular stride.
- **slp-vectorizer**: straight-line / reduction idioms *outside* loops —
  adjacent independent operations get packed.

**Vectorization happens at opt-level 2 and 3 only.** Measured: `fadd.4s`
present at 2/3, zero vector instructions at 0, 1, `s`, and `z`. Cargo's release profile
defaults to opt-level 3, so plain `cargo build --release` already tries; debug
builds never will (this is also why SIMD-heavy deps tell you to raise
opt-level for their package in dev profiles).

## The calibration set — measured probe behaviors

Use these as expectations when reading your own asm (aarch64, opt-level 3):

| Probe | Outcome | Lesson |
|---|---|---|
| `out[i] = a[i] + b[i]` via `zip` | vectorized: `fadd.4s` ×5, interleaved ×4, scalar epilogue | the happy path; map-shaped loops work |
| same via **raw indexing** | also vectorized | modern LLVM hoists bounds checks into an up-front length check — see folklore note below |
| f32 dot `s += a[i]*b[i]` | **muls vectorize (`fmul.4s` ×5), adds stay scalar — 21× `fadd sN`, zero `fmla.4s`**. On x86_64 `+avx2` even the muls stay scalar (0 `vmulps`) | the classic float-reduction failure; the LLVM remark even reports "vectorized" for the mul part — **read the asm, not just the remark** |
| same with `s.algebraic_add(x.algebraic_mul(y))` | vectorized: `fmla` ×5 + `fadd.4s` ×3; x86_64 `+avx2,+fma`: `vfmadd` ×6 | the 1.98 escape hatch works and also contracts to FMA |
| integer wrapping reduction | vectorized (`add.2d` + `addp.2d`) | integer reassociation is free; float is not |
| gather `a[idx[i]]` | not vectorized; on x86_64 with `+avx2` LLVM emitted **zero** `vgather` | restructure the layout (SoA), don't fight it |
| u8·u8 dot | vectorized with `udot.4s` | because `dotprod` is in this target's baseline — verify yours with `rustc --print cfg` |

**Bounds-check folklore is stale for simple shapes.** "Bounds checks always
block vectorization" no longer holds where the check can be hoisted (both zip
and raw indexing vectorized above). It still holds where it can't — so make
lengths provable regardless, with the tools below. **Measured scale of the
residual** (yugr, C++Russia 2026, author-measured on Rust 1.87.0 vs Clang 20.1.7, from
350+ collected sources): safety checks usually cost <5% average, **P95 11%**; bounds
checks alone 3–4% with some tests degrading 10%+; ~80% of inner-loop checks
are bounds-only and they are what blocks vectorization. Workaround catalog
beyond `assert_unchecked` (same deck): two-step reslicing `&v[i..][..n]`
instead of `&v[i..(i+n)]` (dodges the overflow check, rav1d); one hoisted
`assert!(xs.len() == N)` replacing per-iteration checks (jpeg-decoder);
**access the farthest element first** so LLVM sees the max index; `1..(n+1)`
or internal iteration instead of `1..=n` (inclusive ranges emit an extra
overflow guard); `table[i & (SIZE.next_power_of_two()-1)]` masking (AND
beats CMOV on ALU ports, arrays only).
https://github.com/yugr/rust-slides

## Floats: the big exception, and the 1.98 escape hatch

LLVM will not reassociate floats, and Rust exposes no `-ffast-math`. This was
the sharpest community dispute about the 2025 "state of SIMD" survey, and it
was **resolved in-thread** (r/rust, complete 46-comment recovery):

- Western_Objective209: "I have not found this to be the case; even something
  as simple as a dot product often fails to auto-vectorize."
- iwxzr: with no mechanism to *ensure* vectorization, autovec is "generally
  unsuitable for writing computational kernels… it is simply a nice surprise
  gift from the compiler."
- dm603 identified the blocker — IEEE float non-associativity — noting "the
  currently-unstable algebraic operations take care of this, and also allow
  autovec to use fused mul-add too".
- Shnatsel then showed the iterator version "vectorizes just fine, but only if
  you indicate to the compiler that it's allowed to calculate your floats with
  reduced precision" (godbolt.org/z/zs44s8vnv; orlp.net/blog/taming-float-sums/).

**Rust 1.98 (2026-08-20) stabilized `algebraic_add()` / `algebraic_mul()` /
etc.** — stable Rust finally has the float-reassociation opt-in. Plain `+=`
still won't vectorize (re-measured on 1.99.1); reach for `algebraic_add` when a
float reduction must vectorize and the tolerance change is acceptable. On
nightly, `core::simd` lets you write the vertical accumulation explicitly
(measured: an `f32x8` sum-of-squares loop is `fmul.4s`+`fadd.4s`), but the final
`reduce_sum()` is mostly scalar `fadd` (×6, measured) — the 2026 survey calls it
"the worst case for both performance and accuracy".

**There is no automatic FMA contraction — the single most common surprise for
C arrivals.** rustc does *not* emit `vfmadd` for `out[i] = a[i]*b[i] + c[i]`
under `+avx2,+fma`; it emits separate `vmulps`+`vaddps` (FP contraction is
off). Two opt-ins reach it: `f32::mul_add` (exact fused semantics) and, since
1.98, `algebraic_mul`+`algebraic_add` (measured: `vfmadd` ×6 each on x86_64, `fmla`
×5 each on aarch64). **`mul_add` needs FMA at build time:** on baseline x86_64 it
stays correct by calling libm `fmaf` per element (measured), so put it behind
`#[target_feature(enable = "fma")]` dispatch. Pair this with "no global -ffast-math
exists" when explaining why the C code was faster.

**The FP-reduction platform rule (LLVM-side, 2026):** LLVM's own
Vectorizers.md says most targets need a fast-math subset to vectorize FP
reductions, with **AArch64 and RISC-V as exceptions that can emit *ordered
reductions* preserving the exact result**, at lower efficiency than reassociated
ones. "Permitted" ≠ "default": the calibration probe above is a plain f32 fold on
aarch64, and its adds stay scalar on 1.99.1. `algebraic_*` remains the reliable
route. (https://raw.githubusercontent.com/llvm/llvm-project/main/llvm/docs/Vectorizers.md)

**Why multiple accumulators matter even after vectorization**: FP add latency (3–4
cycles) is several times its reciprocal throughput (0.25–1), so a single accumulator
caps the loop at one add per latency period — unroll to independent accumulator
chains, which LLVM also does under `algebraic_*` (Peter Cordes,
https://stackoverflow.com/a/45114487). A strength-reduced
recurrence (`poly(i+1) = poly(i) + …`) is the extreme case: it manufactures
a serial FP loop-carried dependency that cannot vectorize at all —
generalize the recurrence to a larger stride (https://stackoverflow.com/a/72333152).

## Structural blockers LLVM will not overcome (rung-1 rewrite rules)

- **Search loops never auto-vectorize**: "LLVM (and GCC) don't know how to
  auto-vectorize loops whose trip-count can't be calculated up front"
  (Peter Cordes, https://stackoverflow.com/a/73119184). The workaround is
  to *manually* express the unrolling over 2/4/8-element chunks in source
  with branchless conditions (an OR-reduction over the whole array, or a
  `vptest`-shaped accumulate), leaving only the final index extraction
  scalar. Related 2026 LLVM work: early-exit loops now vectorize under
  strict shape restrictions (below) — don't count on it from Rust source
  yet. **The measured proof that one data-dependent exit keeps code scalar**
  (GitHub's `casefold` crate, via
  https://habr.com/en/articles/1069620/): a naive ASCII-fold loop with
  `if *b >= 0x80 { break }` runs ~3.1 GiB/s (Apple M4); making the loop
  *body* branchless but keeping the break measured ~2.6 GiB/s — *slower*
  than naive, because the branchless body's conditional store is skipped
  for most bytes; removing the break entirely (OR every byte into a
  `high_bit_acc`, one check after the loop, unconditional masked store
  `*b |= u8::from(is_upper) << 5` via `b.wrapping_sub(b'A') < 26`) reaches
  ~7.6 GiB/s; the fully branchless arithmetic version lets LLVM emit
  16-byte NEON at >45 GiB/s. Lesson: branch elimination pays only when it
  *unlocks vectorization* — a data-dependent exit is the vectorizer's hard
  wall even when everything else is branchless.
- **Keep conditionals select-shaped in source.** In yugr's GCC dumps, one form lets
  if-conversion build vectorizable IR while the other contains "spurious jumps which
  complicate analysis and break vectorization"
  (https://stackoverflow.com/a/63008805). C-side corollary (GCC `-ftrapping-math`):
  conditional FP ops are blocked when skipped ops must not raise FP exceptions — and
  **AVX-512 masked ops vectorize even then, because masking suppresses FP exceptions
  on inactive lanes** (https://stackoverflow.com/a/76684234).
- **The silent non-inline failure mode (Rust-specific)**: wrapper fns around
  intrinsics compiled *without* the matching target features become
  non-inlined `call`s — rustc compiles them silently and slowly where
  GCC/clang refuse ("inlining failed… always_inline"). Diagnostic: grep
  `cargo asm` output for `call` instructions to your intrinsic wrappers
  (https://stackoverflow.com/a/71806693). History:
  `target-cpu=native` itself once broke intrinsics inlining (rust#83027,
  fixed by PR #83084, 2021-03-17).

## "Wider is slower" — when -Ctarget-cpu=native regresses whole programs

The best-reasoned war story in the forum archive (internals t/17315,
2022-09): every Rust program ran 1.5–2× *slower* with
`-C target-cpu=native` on an AMD FX-8320 (Piledriver/bdver2 — correctly
detected). Root cause (found via Agner Fog's blog 285): on Piledriver,
"memory writes with the 256-bit AVX registers are exceptionally slow…
8–9 times slower than two 128-bit writes" — and "LLVM doesn't seem to be
aware of that, as it happily uses AVX if enabled." Not thermal (35 °C,
sub-5-second runs).

Diagnosis recipe (bjorn3, same thread) for any "native made it slower"
report:

```sh
diff -u <(rustc --print cfg) <(rustc -Ctarget-cpu=<cpu> --print cfg)
# bisect the enabled features one -C target-feature=+X at a time;
# separate scheduler effects from instruction selection with -Ztune-cpu=<cpu> (nightly)
```

Sources: https://internals.rust-lang.org/t/17315 ,
https://www.agner.org/optimize/blog/read.php?i=285 . Modern silicon
replaced this with the double-pump map — references/hardware-costs.md —
but the lesson stands: **measure per-CPU-class before shipping a raised
floor**.

## LLVM vectorizer knobs reachable from Rust

`RUSTFLAGS='-C llvm-args=<knob>'` reaches LLVM's cl::opts directly (each knob below
was accepted by rustc 1.99.1 / LLVM 23.1.1; list them all with
`rustc -C llvm-args=--help-hidden`, and expect names to move between LLVM versions):

- `-force-vector-width=N`, `-force-vector-interleave=N` — override the cost
  model's VF/UF choice.
- `-force-tail-folding-style={none|data|data-without-lane-mask|
  data-and-control|data-with-evl}` and
  `-tail-folding-policy`/`-epilogue-tail-folding-policy` ∈ {dont, prefer,
  must}-fold-tail — control the scalar-epilogue trade.
- `-enable-interleaved-mem-accesses`, `-enable-masked-interleaved-mem-accesses`,
  `-vectorize-memory-check-threshold`, `-vectorizer-min-trip-count`.

Use these to *diagnose* ("would forcing VF 8 change anything?"), not to
ship — they override profitability decisions globally.

**What changed in LLVM 2025-26 that alters "it will never vectorize"
answers** (Vectorizers.md and VPlan.h, re-fetched 2026-11-05):

- **Early-exit loops vectorize** when there is a single strict-shaped exit
  (icmp(load, loop-invariant), no stores, no loads after the exit load, no
  reductions, all memory dereferenceable) — implemented by predicating
  everything after the exit, with the vector loop always leaving through the latch.
  A "Check-First" RFC (discourse.llvm.org/t/91337) proposes relaxing the restriction.
- **Tail folding is on by default for riscv64 `+v` on LLVM 23.1.1** — a zip-add loop
  has no scalar epilogue (measured on rustc 1.99.1); opt out with
  `-C llvm-args=-tail-folding-policy=dont-fold-tail`, which brings the scalar `flw`
  tail back. The EVL variant (data-with-evl) was reported faster on SPEC CPU 2017 and
  TSVC geomeans in July 2025 (llvm-project issue #123069).
- **Epilogue vectorization**: the tail loop itself vectorizes at a smaller
  VF — small-trip-count loops now run vector code for most of their length.

Academic grounding for "verification is mandatory": LLM-Vectorizer (arXiv 2406.04693)
opens on compilers that "frequently miss opportunities to vectorize code", and
AutoVecCoder (arXiv 2605.17978) on autovectorization that "frequently yields
suboptimal results due to conservative static analysis".

## Loop shapes that help (rung 1 rewrites)

- **Handle the tail explicitly**: `chunks_exact(LANES)` + scalar
  `remainder()`; or better, `slice::as_chunks` (stable since 1.88, 2025-06-26),
  which gives you `(chunks, remainder)` without iterator noise. The 2026 survey
  names iterating over `as_chunks()` as the usual way to get reliable results.
- **Beware the `&mut`-iterator inhibition** (WormRabbit, the sharpest
  practitioner detail from the thread): "somewhy passing a `&mut chunk_iter`
  into the loop iterator inhibited the optimization… nested explicit
  indexing, the compiler gets confused. It could probably be solved with
  strategic `assert!` statements." If a refactor mysteriously killed
  vectorization, look for borrows threaded through the loop.
- **Pre-slice every array to equal length + assert, to hoist bounds checks**
  (matklad, Min-of-Three Part 2, author-measured in 2017): a dynamic-time-warping
  kernel went from 293 ms scalar to 52 ms vectorized (`vminpd/vmulpd` ymm) with
  `get_unchecked`, and to about 50 ms in safe code once all six slices were
  pre-sliced to one length. Two traps from the same series: **reverse-iterating one
  input blocks vectorization** (reverse the buffer once at function start instead);
  and reordering nested scalar min/max selects alone (435→287 ms, ~1.5×) wins ILP
  with almost the same assembly — reorder dependence chains before reaching for
  intrinsics.
  https://matklad.github.io/2017/03/18/min-of-three-part-2.html ,
  https://matklad.github.io/2017/03/12/min-of-three.html
- **SWAR can beat real SIMD on short inputs** (serde_json string scanning,
  author-reported, +5/+10/+23% on the twitter and citm_catalog struct and DOM
  columns, in Russian): detecting `\`, `"`, and control chars in ONE u64 pass with
  the Mycroft trick —
  `!c & ((c - 0x2020…20) | ((c ^ b'\\'*0x0101…01) - 0x0101…01) | ((c ^ b'"'*0x0101…01) - 0x0101…01)) & 0x8080…80`
  — 9 bitwise ops. Same article's caution: a two-pass memchr2+scan variant was
  *slower*, and the strlcpy microbenchmark that suggested it was confounded by GCC
  auto-vectorizing one loop but not the other — beware benchmark harnesses whose
  loops vectorize asymmetrically.
  https://habr.com/en/articles/838404/
- **Hand LLVM proofs when checks can't hoist**: first re-slice to one length
  (`let (a, b) = (&a[..n], &b[..n]);`, measured: the loop vectorizes) or `assert!`
  lengths before the loop. If that branch itself measurably costs,
  `core::hint::assert_unchecked` (stable 1.81) states the invariant without one, at
  the price of UB if it is wrong. `std::hint::black_box` does the opposite: it hides
  values from the optimizer, so keep it in benchmarks.
- **Fix layout blockers**: `#[repr(packed)]`/misaligned struct fields can block
  vectorization on their own.
- **Stay contiguous.** `&[T]` not `Vec<Vec<T>>`; restructure gathers into
  strided passes instead.
- **Know the scope limit** (WormRabbit): autovec is "quite reliable for
  relatively simple computations… Unfortunately, it doesn't scale that well to
  function calls." Beyond simple map/reduce shapes, move to rung 2.

## Cross-language receipts: autovec is not a contract, ecosystem-wide

When a stakeholder pushes "just let the compiler vectorize it", the receipts
from other ecosystems that formally abandoned that strategy:

- **Java**: JEP 529 (Vector API) — "even after decades of research —
  especially for FORTRAN and C array loops — it seems that auto-vectorization
  of scalar code is not a reliable tactic"; HotSpot's machinery "works only
  on special occasions". https://openjdk.org/jeps/529
- **Go**: golang/go#80857 — "The compiler performs no auto-vectorization";
  the issue reports for a []uint8 min reduction ~1.5 GB/s scalar vs ~90 GB/s
  AVX-512 (~60×). Its remedy, still a backlog proposal, is recognizing specific
  loop idioms and rewriting them into runtime kernels, not a general
  vectorizer. https://github.com/golang/go/issues/80857
- **Compiler research agrees on the blockers**: CGO 2026's OML-vect
  (paper-reported) identifies **reductions and poor data layout** — not
  instruction selection — as the two blockers to auto-vectorizing
  transformer kernels; an MLIR reduction-detection pass + compile-time
  transpose reaches 94% (x86) / 91% (RISC-V) of baseline, exceeding
  manually vectorized libraries by ~2%/~8%. Fix the reduction and the
  layout first; that is rung 1 and rung 4 of this ladder.
  https://2026.cgo.org/details/cgo-2026-papers/29/Enabling-Automatic-Compiler-Driven-Vectorization-of-Transformers

## Reading the tea leaves — inspection toolchain

- **cargo-show-asm 0.2.64** (`cargo asm --rust --intel --mca`): per-function
  asm interleaved with Rust source; works on stable and defaults to release;
  llvm-mca integration via `--mca`. Full useful flags: `--lib|--bin|--test`,
  `--release|--dev|--profile`, `--llvm`, `--llvm-input`, `--mir`, `--wasm`,
  `--callers-of`, `--everything`, `--json`, `--native`, `--target-cpu=CPU`. A small
  leaf fn can report `Can't find any items matching` (see the hand-driving note
  below). Gotchas when piping its output to standalone mca:
  the `--rust` interleave emits a raw source line without `//` (parse error)
  and truncated `.cfi_startproc` yields "Unfinished frame!" — strip cfi lines,
  or just use `--mca` directly.
- **LLVM remarks**: `-C remark=loop-vectorize -C debuginfo=1` prints e.g.
  `loop-vectorize (success): vectorized loop (vectorization width: 4,
  interleaved count: 4)` or `loop-vectorize (analysis): loop not vectorized: ...`.
  `debuginfo=1` is required for locations (which often resolve into inlined core
  code). `remark=all` drowns the signal in regalloc noise, and rustc has no
  `-Rpass` family (`error: Unrecognized option: 'R'`). **Default multi-CGU builds
  print nothing, because they go through thin-local LTO** (measured: 0 lines at
  default CGUs and `-C codegen-units=16`, even with `--emit=asm --out-dir`; all
  lines with `-C codegen-units=1` or `-C lto=off`). `--emit=asm -o file` prints
  because it forces one CGU. Through cargo:

  ```sh
  RUSTFLAGS='-C remark=loop-vectorize -C debuginfo=1' \
    CARGO_PROFILE_RELEASE_CODEGEN_UNITS=1 cargo build --release
  # or CARGO_PROFILE_RELEASE_LTO=off
  ```

  Those settings change the build being inspected, so confirm the shipping profile
  with `cargo asm`.
- **cargo-remark 0.1.2** (last published 2023): renders remarks as a
  filterable HTML site (`cargo remark build` / `cargo remark wrap -- <cmd>`);
  needs nightly for `-Zremark-dir`.
- **`--emit=llvm-ir`**: spotting `<N x f32>` types in the IR is often faster
  than reading asm.
- **godbolt.org** for shareable one-function experiments.
- **llvm-mca**: static throughput estimates; it does **not** model fetch/
  decode, branches, or caches — estimates only, benchmarks decide. On macOS it
  is not on PATH: Homebrew's keg-only LLVM has it at
  `/opt/homebrew/opt/llvm/bin/llvm-mca` (verified runnable, LLVM 22.1.2);
  Xcode's and rustup's llvm-tools do not include it. uiCA (Intel basic-block
  simulation, generally more accurate on Intel) is documented but absent from
  a stock macOS host.
- **Hand-driving rustc gotchas**: at opt-level 3 small leaf `pub` fns vanish from
  a library's asm, because automatic cross-crate inlining treats them as `#[inline]`
  (measured: all return under nightly `-Zcross-crate-inline-threshold=never` and at
  opt-level 0). Mark the function `#[inline(never)]` or `#[unsafe(no_mangle)]`; bare
  `#[no_mangle]` is a hard error on edition 2024.

## CI regression tracking

Autovectorization is a complexity cap, not a contract: "If something
vectorizes today that doesn't necessarily mean it still will in a year from
now." For every loop that must stay vectorized, add a CI check that builds
release and **greps `cargo asm` output** for the expected vector instructions
(remark greps work only with one CGU or LTO off, which is not the shipping build),
so a compiler bump that silently scalarizes a hot loop fails the build instead of
shipping.

## ISA flags and the shippable middle ground

- `-C target-cpu=native`: targets the host. Fine locally; **never for
  distributed binaries** ("crash or misbehave" on other CPUs).
- `-C target-feature=+avx2,+fma`: verified to switch codegen to ymm;
  `+avx512f,+avx512vl` → zmm, as do `-C target-cpu=znver4/znver5`. Remember: these are *permissions*, not requests
  — see the no-FMA-contraction section for what still won't happen.
- `-C target-cpu=x86-64-v2/v3/v4`: the practical "raise the whole baseline"
  knobs between plain x86_64 and per-feature enables — the shippable middle
  ground for binaries with a known deployment floor. Measured: `x86-64-v4`
  autovectorizes with ymm, not zmm, as do `skylake-avx512` and `icelake-server`.
- Project-wide flags belong in `.cargo/config.toml`, scoped per target:

```toml
# .cargo/config.toml
[target.'cfg(target_arch = "x86_64")']
rustflags = ["-C", "target-cpu=x86-64-v3"]   # build-time floor; know your fleet
```

  (In cargo-pgo workflows keep rustflags under `[target.<…>]`, not `[build]`,
  or the tool's flags get overridden — cargo-pgo #49.)
- **vzeroupper**: LLVM inserts it when leaving ymm/zmm code (visible in
  `#[target_feature(enable = "avx2")]` output), so AVX/SSE transitions need no manual
  work outside hand-written asm. Each crossing still costs, so keep wide paths
  self-contained.
- Vector widths on NEON follow 128-bit lanes: width 4 for f32, 16 for u8, 2
  for u64 — read counts against that rule, not against a fixed "4 or 8".

## When rung 1 is exhausted

If after these rewrites the loop still won't vectorize (data-dependent exits,
cross-iteration dependencies, float semantics you cannot relax, or gathers
you cannot restructure), go to rung 2 (references/portable-simd.md) or rung 3
(references/intrinsics.md). If the blocker is memory layout, rung 4
(restructure) beats both — SIMD over scattered data loses to scalar over
contiguous data.
