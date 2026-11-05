# Codegen inspection and whole-binary optimization tooling

Which tool answers which question, and the status of each on this class of
host (facts verified on an Apple M3 Max / macOS 27 with rustc 1.99.1 / LLVM
23.1.1 and Homebrew LLVM 22.1.2, 2026-11-05):

| Question | Tool |
|---|---|
| Did this function vectorize / what asm ships? | cargo-show-asm (`cargo asm`) |
| *Why* didn't LLVM vectorize/optimize this? | `-C remark=...` or cargo-remark |
| Static throughput estimate of a kernel | llvm-mca (via cargo-show-asm `--mca`) |
| Where does time go in the whole binary? | profilers (see references/measurement.md) |
| Squeeze the whole binary without touching code | PGO, then BOLT |
| Superoptimize this instruction sequence | (research tools — mostly dormant; see last section) |

## cargo-show-asm (0.2.64) — the workhorse

Per-function disassembly/asm, works on **stable** Rust, defaults to the
release profile. Exercised on 0.2.63 (0.2.64 only adds a cargo workaround and
dependency bumps): `cargo asm --lib kern_sum --rust` interleaved ARM64 asm
with the Rust source lines, and `--mca` with Homebrew's llvm-mca on PATH
printed the full llvm-mca report.

Full flag set: `--lib|--bin|--test|--bench|--example`,
`--release|--dev|--profile`, `--rust` (interleave source), `--intel/--att`,
`--llvm` (emit LLVM IR), `--llvm-input`, `--mir`, `--wasm`, `--disasm`,
`--mca` + `-M/--mca-arg`, `--target`, `--target-cpu`, `--native`,
`--simplify`, `--callers-of`, `--everything`, `--json`.

The item name is a filter: if it matches several items you get a numbered
list to pick from, and a function that was inlined away reports
`Can't find any items` (see Hand-driving rustc).

**Gotchas when piping `cargo asm` output to a standalone mca**:
- The `--rust` interleave emits a raw source line without a `//` comment
  prefix — llvm-mca throws a parse error.
- Truncated `.cfi_startproc` directives yield "Unfinished frame!".
- Workarounds: strip the cfi lines and interleave markers before piping,
  or just use `--mca` and let cargo-show-asm drive llvm-mca itself.

What to look for: `vaddps`/`vmulps`/`vfmadd*` (x86), `add.4s`/`fmla`
(aarch64). Two codegen facts you will otherwise misread:

- **No automatic FMA contraction** — the most common surprise for C
  arrivals. Under `+avx2,+fma`, rustc emits separate `vmulps`+`vaddps` for
  `out[i]=a[i]*b[i]+c[i]`. Two explicit routes reach `vfmadd`/`fmla`:
  `f32::mul_add`, and since 1.98 `algebraic_mul`+`algebraic_add` (each
  measured at 6 `vfmadd` on x86_64, 5 `fmla` on aarch64). On baseline x86_64
  without `+fma`, `mul_add` calls libm `fmaf`, so check the asm. Rust exposes
  no global `-ffast-math`; `algebraic_*` is the per-operation opt-in.
- A function can be "vectorized" per the remark while part of it is scalar
  (the f32 dot-product probe on aarch64: vectorized multiplies, 21 scalar
  adds). Read the asm, not just the remark.

## LLVM optimization remarks

The flag form is `-C remark=<pass>`, plus `-C debuginfo=1` for source
locations (they often resolve into inlined core code). What the output
looks like when it works:

```
note: .../core/src/iter/range.rs:1100:12 loop-vectorize (success):
      vectorized loop (vectorization width: 4, interleaved count: 4)
note: src/lib.rs:7:107 loop-vectorize (analysis): loop not vectorized:
      Early exit loop with store but no supported condition load
```

**Delivery caveat — the flags can be correct and still print nothing.**
Default multi-CGU builds go through thin-local LTO and print no remarks.
One codegen unit, or LTO off, brings them back. Measured on macOS aarch64,
rustc 1.99.1, 2026-11-05 (remark lines printed):

| Invocation (each with `-C remark=loop-vectorize -C debuginfo=1`) | Lines |
|---|---|
| `cargo build --release` | **0** |
| `CARGO_PROFILE_RELEASE_CODEGEN_UNITS=1 cargo build --release` | 2 |
| `CARGO_PROFILE_RELEASE_LTO=off cargo build --release` | 2 |
| `rustc -C opt-level=3 --emit=link` | **0** |
| `rustc -C opt-level=3 -C codegen-units=1 --emit=link` | 7 |
| `rustc -C opt-level=3 -C lto=off --emit=link` | 7 |
| `rustc -C opt-level=3 --emit=asm` (no CGU count set: forces one CGU) | printed |
| `rustc -C opt-level=3 -C codegen-units=16 --emit=asm --out-dir d` | **0** |

The cargo route for scripts and CI:

```sh
RUSTFLAGS="-C remark=loop-vectorize -C debuginfo=1" \
  CARGO_PROFILE_RELEASE_CODEGEN_UNITS=1 cargo build --release
```

That changes the codegen units, so it can change what vectorizes. Confirm
the result in the asm of the profile you actually ship.

- Filter per pass with `-C remark=<pass>` (e.g. `-C remark=loop-vectorize`)
  — `remark=all` drowns the signal in size-info/regalloc noise. Do not
  substitute clang's `-Rpass`/`-Rpass-missed`/`-Rpass-analysis` flags here:
  rustc has no such options — `rustc -Rpass=loop-vectorize` fails with
  `error: Unrecognized option: 'R'`. The `-C remark=` form is the only rustc
  route.
- **cargo-remark 0.1.2** (last published 2023-09-28) renders remarks as a
  filterable HTML site: `cargo remark build` or `cargo remark wrap -- <cmd>`;
  needs nightly for `-Zremark-dir` (`RUSTUP_TOOLCHAIN=nightly`). Verified on
  nightly 1.101: the site builds, but the same caveat applies — a default
  build recorded zero `loop-vectorize` entries,
  `CARGO_PROFILE_RELEASE_CODEGEN_UNITS=1` recorded them.
- Remember the complexity cap: grep-check in CI the asm you depend on,
  because what vectorizes today may not next release (Shnatsel).

## Hand-driving rustc (gotchas)

- `--emit=asm` with no CGU count set compiles one codegen unit into one `.s`.
  An explicit `-C codegen-units=16 --emit=asm --out-dir d` writes one `.s`
  per CGU (measured: 16); adding `-o` instead warns and resets to one.
- At opt-level 3 a bare `rustc --emit=asm` of a library omits small leaf
  `pub` fns, including ones with loops or bounds checks, and `cargo asm`
  reports `Can't find any items`. That is automatic cross-crate inlining:
  rustc treats them as `#[inline]`, so no standalone body is emitted (nightly
  `-Zcross-crate-inline-threshold=never` brought them back). Workarounds:
  `#[inline(never)]` or `#[unsafe(no_mangle)]`; bare `#[no_mangle]` is an
  error on edition 2024. Or ensure reachability from a binary.
- Stable alternatives when cargo-show-asm doesn't fit: `cargo-binutils`
  (`rust-objdump`), `--emit=llvm-ir` (spotting `<N x f32>` vector types in
  IR is often faster than reading asm), godbolt.org.

## llvm-mca and uiCA

- llvm-mca estimates **static throughput**; it does **not** model fetch/
  decode, branches, or caches — treat it as a lower-bound pipeline model,
  never as a latency prediction.
- **On macOS**: llvm-mca exists only via Homebrew's keg-only LLVM at
  `/opt/homebrew/opt/llvm/bin/llvm-mca` (22.1.2 on this host; reports
  "Host CPU: apple-m3"). It is merely not on PATH. Xcode's toolchain ships
  `llvm-*` tools *without* mca or bolt; rustup's llvm-tools has
  llvm-profdata but neither mca nor bolt. Fix — put Homebrew's LLVM on PATH
  first, then let cargo-show-asm drive mca:

  ```sh
  export PATH="/opt/homebrew/opt/llvm/bin:$PATH"
  cargo asm --mca ...
  ```
- Cross-arch estimates work: the same binary was run with
  `-mtriple=x86_64 -mcpu=haswell`.
- **uiCA** (Intel basic-block simulation from uops.info data, generally
  more accurate on Intel than llvm-mca) is absent from this host; cited
  from its docs only.

## PGO — the flag canon (Kobzol, re-verified 2026-11-05)

Preferred route is cargo-pgo 0.3.0: `cargo pgo build` → run representative
workload(s) → `cargo pgo optimize`. `cargo pgo info` checks the environment;
`rustup component add llvm-tools` supplies `llvm-profdata`.

Raw flags, for scripts and CI (this exact recipe was run end to end against
a binary with a registry dependency):

```bash
HOST=$(rustc -vV | sed -n 's/^host: //p')
PROFDATA="$(rustc --print sysroot)/lib/rustlib/$HOST/bin/llvm-profdata"
PGO_DIR="$PWD/pgo-data"
rm -rf "$PGO_DIR"

RUSTFLAGS="-C profile-generate=$PGO_DIR" cargo build --release --target "$HOST"
"./target/$HOST/release/myapp"   # run the representative workload(s)
"$PROFDATA" merge -o "$PGO_DIR/merged.profdata" "$PGO_DIR"
RUSTFLAGS="-C profile-use=$PGO_DIR/merged.profdata" cargo build --release --target "$HOST"
```

Each piece is there for a reason (see the
[rustc PGO chapter](https://doc.rust-lang.org/rustc/profile-guided-optimization.html)):

- **Absolute paths.** Cargo runs rustc from varying directories: a relative
  `-C profile-use=merged.profdata` failed with "does not exist" while
  compiling registry dep memchr.
- **`--target`** keeps `RUSTFLAGS` away from build scripts, so they don't
  scatter `.profraw` files.
- **`LLVM_PROFILE_FILE` is read when the workload runs, not at build time.**
  Set on the `cargo build` line it never reaches the workload (measured: the
  profile landed in the cwd and `llvm-profdata merge` failed on the empty
  directory). If you want it, put it on the run:
  `LLVM_PROFILE_FILE="$PGO_DIR/%m_%p.profraw" ./app`.
- **`RUSTFLAGS` replaces config rustflags outright.** Cargo's four flag
  sources are mutually exclusive (measured: a `[target.<triple>]` flag
  vanished once `RUSTFLAGS` was set). Repeat any config flags, such as
  `target-cpu`, identically in both builds.

Caveats that still hold:
- In `.cargo/config.toml`, rustflags belong under `[target.<triple>]`, not
  `[build]`, or cargo-pgo overrides *your* flags (cargo-pgo README, #49;
  measured on 0.3.0).
- Kobzol's 2023 post found Debian/Ubuntu BOLT packages broken (not re-tested
  since) and notes LLVM GitHub releases include a precompiled `llvm-bolt`
  since LLVM 16 — or build it yourself, or use a container.

## BOLT — post-link optimizer

- Worth it late: Kobzol reports ~2–5% cycles from enabling BOLT for the LLVM
  inside rustc, on top of PGO
  ([post](https://kobzol.github.io/rust/cargo/2023/07/28/rust-cargo-pgo.html)).
  rustc's x86_64 Linux dist builds are PGO+BOLT-optimized; `opt-dist` keeps
  BOLT off on aarch64 (its source comment says broken as of December 2024), and
  bootstrap's `RUSTC_BOLT_LINK_FLAGS` adds the link flag.
- Requires linking with `-Wl,-q` (`RUSTFLAGS="-C link-args=-Wl,-q"`) so
  relocations survive, then: `llvm-bolt <exe> -instrument -o <exe>.inst` →
  run the workload → `merge-fdata *.fdata > combined.fdata` →
  `llvm-bolt <exe> -o <exe>.bolt -data=combined.fdata`. cargo-pgo wraps this
  and adds the link flag. Combined with PGO, in order: `cargo pgo build`, run;
  `cargo pgo bolt build --with-pgo`, run the `-bolt-instrumented` binary;
  `cargo pgo bolt optimize --with-pgo`. Its README marks BOLT support
  experimental.
- **Linux-only by design** — [llvm #72205](https://github.com/llvm/llvm-project/issues/72205)
  (open since 2023-11-14, no comments) records that BOLT supports only Linux,
  with no plans for Windows or macOS. BOLT's README scopes it to x86-64/AArch64
  ELF binaries linked with `--emit-relocs`/`-q`, and the instrumented binary
  must *run* on Linux to produce `.fdata`.
- **From a Mac, the practical route is Docker/Linux CI** — cargo-pgo's README
  recommends Docker for BOLT. Homebrew has no llvm-bolt formula, and its LLVM
  ships no bolt binary.

### The measured LTO→PGO→BOLT ladder, and its production caveat

A public end-to-end measurement of the whole ladder on one Rust service
(Sentry's Symbolicator; community benchmark by zamazan4ik in
[getsentry/symbolicator#1334](https://github.com/getsentry/symbolicator/issues/1334),
third-party: Ryzen 9 5900X, rustc 1.74, wrk 10 threads/50 conns/30s, linux.dmp
fixture, turbo disabled):

| Build | req/s | avg latency |
|---|---|---|
| release | 2,685.82 | 18.60 ms |
| +LTO | 3,106.16 (+15.7%) | 16.09 ms |
| +PGO (cargo-pgo) | 3,644.55 (+35.7% cum.) | 13.71 ms |
| +LLVM BOLT | 3,897.93 (+45.1% cum.) | 12.82 ms |

The issue contains the full recipe (profile, cargo-pgo, BOLT, and a
`signal_hook` hack to force `__llvm_profile_write_file` on Ctrl+C because custom
signal handling swallowed PGO dumps).

**The caveat that matters more than the ladder**: Sentry then shipped the
1CGU+LTO rung in its production Docker images and reported that "the results on
CPU usage in production were underwhelming", with not even "a tiny dent in the
graphs" (vendor-reported, no cause given). A wrk benchmark showing +15.7% for
that rung did not show up in production CPU. Treat the ladder as a candidate
generator, and validate against production telemetry before claiming the win
(see the benchmark→production section in `references/measurement.md`).

## UB detection — run these before shipping any unsafe in the hot path

Sanitizer results below were run on this Mac with nightly on 2026-11-05. Miri is
not installed here, so its facts come from its README and repository.

- **[Miri](https://github.com/rust-lang/miri)** (`cargo +nightly miri test` /
  `miri run`): interprets the program's MIR and catches undefined behavior that
  type-checking cannot: unaligned references, out-of-bounds, invalid
  `MaybeUninit::assume_init`, data races in interpreted code, dangling
  `from_raw_parts`. It can run SIMD: `core::simd` is covered, and its repository
  has modules for x86 intrinsics through AVX2 (its README says "very few" AVX-512)
  and for aarch64. Enable a feature for the program with
  `RUSTFLAGS="-Ctarget-feature=+avx2" cargo miri test`. It stops with an explicit
  "unsupported operation" error on what it can't run, rather than skipping it. Use
  it for correctness, never for throughput numbers.
- **[Sanitizers](https://doc.rust-lang.org/unstable-book/compiler-flags/sanitizer.html)**
  (nightly, always with `--target`):
  - ASan (heap/stack overflows, use-after-free): supported on
    `aarch64-apple-darwin` and `x86_64-apple-darwin` as well as Linux.
    `RUSTFLAGS=-Zsanitizer=address cargo +nightly run --target aarch64-apple-darwin`
    reported a planted heap use-after-free here.
  - TSan (data races, the tool for auditing hand-rolled atomics before loom's
    exhaustive model): also on Apple targets and Linux, and it needs an
    instrumented std:
    `RUSTFLAGS=-Zsanitizer=thread cargo +nightly run -Zbuild-std --target aarch64-apple-darwin`
    reported a planted data race here (the first std rebuild takes minutes).
  - MSan (uninitialized reads, pairs with `MaybeUninit` code): `aarch64` and
    `x86_64` Linux and x86_64 FreeBSD only, with `-Zbuild-std`. From a Mac, run it
    in a Linux container or CI. All program code must be instrumented, or it
    reports false positives.
- **Concurrency models**: loom (exhaustive interleaving, the lock-free
  default) and shuttle (randomized, scales further) — see
  rust-parallel-cache/references/concurrent-maps-lockfree.md. Miri also
  implements a happens-before model for interpreted code, but loom's
  state exploration is the stronger check for small shared-state pieces.

## Superoptimizer status (2026-11) — check before promising any of these

- **Souper** (google/souper): **archived**, last push 2024-08-28. Its last
  LLVM bump is PR #880 "Bump to llvm 18" (2024-05-30), and `build_deps.sh`
  pins a *patched* LLVM 18.1.6 fork (regehr/llvm-project, disable-peepholes
  branch). Its own Rust/Cargo instructions PR (#855, 2022) never merged. The
  one live Rust↔Souper path is Cranelift: `cranelift-codegen`'s optional
  `souper-ir` dep with the `souper-harvest` feature dumps optimization
  candidates as Souper IR (souper-ir 2.1.0, from 2020, ~2M DL).
- **STOKE** (StanfordPL/stoke): dormant — default branch last commit
  2020-12-04, last release 2.1 (2015). The project site is still up.
- **The active successor line is e-graphs**: egg 0.11.0 (2025-12-04; repo
  active 2026-09-28), egglog 3.0.0 (2026-08-19; active 2026-11-02), Herbie 2.3
  (2026-07-31, for floating-point accuracy — repo herbie-fp/herbie). Equality
  saturation has reached an XLA pass in research
  ([Mind the Abstraction Gap](https://2025.splashcon.org/details/OOPSLA/42/Mind-the-Abstraction-Gap-Bringing-Equality-Saturation-to-Real-World-ML-Compilers),
  OOPSLA 2025).
- Practical stance: none of these is a routine Rust workflow tool today.
  If a user asks to "superoptimize" a sequence, what actually works is the
  ladder in SKILL.md plus the inspection tools above; mention egg only if
  they want to research rewrite rules, and Souper only via Cranelift
  harvesting.

### Published results that set expectations (2024-2026)

When someone asks for superoptimization-style wins, the field's own
measured ceilings are the honest frame:

- **[Minotaur](https://arxiv.org/abs/2306.00229)** — a SIMD-oriented
  synthesizing superoptimizer (LLVM IR, integer and float vectors): average
  **7.3% on the GMP benchmark suite (max 13%) and 1.5% on SPEC CPU 2017** (max
  4.5%). Verified instruction-level search on already-optimized code gave
  single-digit averages here.
- **[SuperCoder](https://arxiv.org/abs/2505.11480)**: an 8,072-program assembly
  superoptimization benchmark (avg 130 lines); the strongest of 23 evaluated
  LLMs (Claude-opus-4) passes only **51.5%** of tests, with a 1.43× average
  speedup over `gcc -O3`. A model fine-tuned with reinforcement learning reached
  95.0% correctness. Treat any LLM-generated "faster kernel" as untested code
  until verified against the oracle.
- **[Hydra](https://users.cs.utah.edu/~regehr/generalization-oopsla24.pdf)**
  (PACMPL 2024): generalizes peephole optimizations with program synthesis.
  **[Numerical Superoptimization for Library Learning](https://arxiv.org/abs/2603.24812)**
  asks which primitives are worth implementing at all, not only how to make
  kernels faster.
- **[PrediPrune](https://arxiv.org/abs/2509.16497)** uses machine learning to
  prune Souper's verification work: Souper is archived upstream but researchers
  still build on it.
- Tensor-program superoptimizers ([Mirage](https://arxiv.org/abs/2405.05751)
  (OSDI'25), [Prism](https://arxiv.org/abs/2604.15272),
  [Axon](https://arxiv.org/abs/2606.26344)) show a transferable pattern. Prism
  calls it a **two-level search**: symbolic, family-level pruning first, then
  concrete instantiation. Axon selects the best variant empirically. That is
  also a sane manual workflow: enumerate algorithm *shapes*, cost-model them,
  then benchmark only the finalists.

## The condensed end-to-end workflow

Release build → inspect with cargo-show-asm → if not vectorized, read the
`-C remark=<pass>` output (single-CGU build) for the reason and fix the loop
shape → widen the ISA locally with
`-C target-cpu=native` / runtime-dispatch for shipped binaries → estimate
with llvm-mca (uiCA on Intel), **measure with criterion** → PGO, then
BOLT (Linux/Docker) for whole-binary wins. The sub-skills own the middle
rungs; this file owns the inspection and whole-binary ends.
