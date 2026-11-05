---
name: rust-simd-crates
description: >
  Replace a slow Rust path by adopting an existing SIMD-accelerated crate instead of
  hand-writing kernels. Use whenever the user wants to swap in a faster crate for JSON,
  hashing, compression, UTF-8 validation, base64/hex, CRC, FFT, BLAS/linear algebra,
  crypto, image codecs, or search — "use simd-json instead of serde", "is there a crate
  that does X with AVX2/NEON", "which SIMD crate should I pick", "why is my
  serde_json/regex path slow", "faster JSON/hashing/compression/CRC/base64/FFT/BLAS".
  Covers crate selection, runtime-vs-compile-time dispatch caveats, feature-flag swaps,
  the serde_json → simd-json/sonic-rs migration, and benchmark-before-adopt discipline.
  Does NOT fire on "why didn't my loop vectorize", hand-writing AVX2/NEON/AVX-512/SVE
  kernels, std::simd/wide/pulp/fearless_simd kernel authoring, multiversioning or
  runtime-dispatch mechanics (rust-simd-kernels); generic "make this Rust faster"
  triage, profiling, PGO/BOLT (rust-superopt); rayon/thread-pinning/false sharing
  (rust-parallel-cache); thread-per-core service design (rust-fast-architecture).
---

# Rust SIMD crate adoption — pick an accelerated crate before writing any kernel

Adopt before you write. A mature Rust project gets SIMD today via runtime-dispatching,
stable-Rust crates — memchr (1.68B downloads), aho-corasick/regex prefilters, simdutf8,
simd-json, blake3, crc32fast, flate2+zlib-rs — with zero nightly or `target-cpu`
requirements. Hand-written SIMD is a last resort owned by `rust-simd-kernels`; this
skill's whole job is to make it unnecessary.

All crate versions, dates, and download counts below are as of 2026-11-05 (crates.io
API), and source-level claims were re-grepped that day from the published crate
tarballs. Every speedup number from a crate's own README/CI is **vendor-reported** —
none were reproduced here; label them as such and benchmark before adopting (see
"Benchmark before adopting"). Numbers marked **[local]** were measured on an Apple M3 Max
with rustc 1.98.1 on 2026-10-02 and were not re-run for this revision.

## When to use this skill

- "Use simd_json instead of serde_json" / "make my JSON path faster"
- "Is there a crate that does X with AVX2/NEON?"
- "Which SIMD crate should I pick for hashing/compression/FFT/BLAS/…?"
- "Why is my serde_json/regex/UTF-8/CRC path slow?" — when the expected answer is
  a crate swap; if the question is generic triage/profiling (slow for non-SIMD
  reasons), route to **rust-superopt**; if it is choosing a wire/serialization
  format or a service stack (HTTP/gRPC/REST), route to **rust-service-comms**.

Route elsewhere (do not take these over):
- "Why didn't my loop vectorize", "hand-write an AVX2 kernel", "port these C
  intrinsics", "is AVX-512/SVE stable" → **rust-simd-kernels**
- Generic "make this Rust faster / profile this / set up PGO" → **rust-superopt**
- rayon, pinning, false sharing, NUMA → **rust-parallel-cache**
- roaring bitmaps / bitsets / rank-select or other compact-structure picks → **rust-succinct-structures**
- thread-per-core, sharding, lock contention → **rust-fast-architecture**

Boundary with rust-simd-kernels (both skills mention wide/pulp/fearless_simd):
**choosing** one of them as a dependency is this skill's job (pick guidance in
`references/crates-numeric-media.md`); **writing kernels with** them —
multiversioning, dispatch mechanics, `std::arch` — is rust-simd-kernels'.

## The golden dispatch rule

**Prefer runtime-dispatched, stable-Rust crates.** sonic-rs is the surveyed crate whose
README tells you to build with `-C target-cpu=native`. On x86_64, several others also
select kernels at compile time (table below) but stay correct at baseline. So:

1. **Never require nightly** for a crate swap. On stable 1.99.1 with no `target-cpu`
   flags, 40 of the crates below built on `aarch64-apple-darwin` and 38 of them passed
   `cargo check --target x86_64-unknown-linux-gnu` (blake3 and zstd were left out
   because they compile C/asm for the target). Only flate2+zlib-rs, simd-json, sonic-rs,
   and base64 were also run; simd-json's `Deserializer::algorithm()` returned NEON on
   the M3 Max host. Building proves nothing about which kernel a given CPU gets.
2. **Never instruct `-C target-cpu=native` for distributable binaries.** The zlib-rs
   repository README says such binaries "almost certainly crash" on systems without the
   specified CPU. `-Ctarget-cpu=native` is fine for local experiments only.
3. **sonic-rs has no runtime path.** Its SIMD is chosen at compile time (one `cfg_if` in
   `src/util/arch/mod.rs`; no `is_x86_feature_detected!` anywhere). On x86_64 the
   advertised kernels need `avx2` **and** `pclmulqdq` **and** `sse2` compiled in. A
   default `x86_64-unknown-linux-gnu` build **silently compiles the fallback bit-scanning
   path**, and `sonic-simd` emulates its 256-bit vectors over SSE2, with no warning.
   **`-C target-cpu=x86-64-v3` is not enough: v3 and v4 do not include `pclmulqdq`**
   (`rustc --print cfg --target x86_64-unknown-linux-gnu -C target-cpu=x86-64-v3`). Add
   `-C target-feature=+pclmulqdq` or use `-C target-cpu=haswell`. On aarch64, NEON is
   baseline, so the NEON kernels compile with no flags.
4. **jiter is compile-time too, but at baseline width** (SSE2/NEON), so it needs no
   build flags — it is width-capped, not flag-gated. Do not categorize it as
   SIMD-free (it ships `src/simd/`) nor as the AVX2 pick (that's simd-json/sonic-rs).
5. **zlib-rs is runtime-dispatched only with its `std` feature.** In 0.6.8,
   `src/cpu_features.rs` calls `is_x86_feature_detected!` for sse/sse4.2/avx2+bmi1+bmi2
   (cached in an `AtomicU32`)/avx512f/pclmulqdq and `is_aarch64_feature_detected!` for
   neon/crc, all behind `cfg(feature = "std")`; without it those checks return false
   unless the features are compiled in. Through flate2 that feature comes from
   **`runtime_detection`**, which `default-features = false` drops. Its README's
   `-Ctarget-cpu=native` advice is optional extra codegen, not a SIMD requirement.

### Compile-time-dispatch offenders (require build-flag control)

| Crate | Dispatch | Consequence |
|---|---|---|
| `sonic-rs` | compile-time only | On x86_64, silent fallback path without `avx2`+`pclmulqdq` compiled in (`x86-64-v3` alone misses `pclmulqdq`); 512-bit kernels also need the opt-in `avx512` feature |
| `xxhash-rust` | all detection compile-time | README: "user is encouraged to enable these accelerations (for example via `-C target_cpu=native`)" — without flags you sit at SSE2 on x86_64 |
| `glam` | compile-time features only | SSE2 default on x86_64 / NEON default on aarch64 is fine; anything wider needs build flags |
| `wide` | build-time only | README: runtime detection and crates like multiversion "do not work with `wide`" — only pick it when you control build flags |
| `jiter` | compile-time at baseline width | No flags needed; capped at SSE2/NEON |
| `atoi_simd` | compile-time only | README: "needs the `target-feature` or `target-cpu` flags set, or it will fallback to non-SIMD functions" |
| `ahash` | AES path compile-time only | Needs `target_feature = "aes"`; default x86_64 builds use the fallback hasher. `runtime-rng` only seeds keys, and there is no CPU detection in its source |

Silent-degradation traps — kernels that quietly don't engage (check before shipping):
- **`flate2` with `default-features = false, features = ["zlib-rs"]`** (the line in
  flate2's own README) leaves zlib-rs without `std`, so x86 AVX2/PCLMULQDQ and aarch64
  CRC detection are off. Add `"runtime_detection"`, and confirm `zlib-rs feature "std"`
  appears in `cargo tree -e features -i zlib-rs`.
- **`memchr` under `no_std`** loses runtime AVX2 detection (AVX2 detection needs the
  crate's `std` feature).
- **`aho-corasick` under `no_std` on x86_64**: its `is_available_ssse3()/is_available_avx2()`
  return **false**, silently disabling the Teddy SIMD kernels unless the whole build
  enables the target features.
- **`bytecount` on x86/x86_64** has no default features: its SSE2/AVX2 paths need the
  opt-in `runtime-dispatch-simd` feature. (aarch64 and wasm32 paths are unconditional.)
- **`base64`** ≥ 0.23: SIMD lives in the `Simd` engine. Code using the
  `general_purpose` engines stays on the scalar path after the version bump.
- **`httparse` under `no_std`**: `build.rs` disables SIMD and only prints a cargo warning.

## Horizontal SIMD: filtering metadata, not payloads

Some of the most widely deployed SIMD in Rust runs over **metadata**, not payload bytes:
hashbrown's SwissTable probe (std `HashMap` since 1.36; std 1.99.1 vendors hashbrown
0.17.1). Each slot carries 1 control byte holding a 7-bit H2 tag taken from the top of the
hash; on x86 slots are scanned in groups of 16 with one SSE2 `_mm_cmpeq_epi8` +
`_mm_movemask_epi8`, a ~1/128 per-slot false-positive filter that decides whether the key
array is touched at all. The source's rationale is a portable lesson in *algorithm over
width*: **AVX is deliberately skipped** because it "would require runtime dispatch" and
"the probability of finding a match drops off drastically after the first few buckets".
The same comment still records a rejected NEON attempt (multi-cycle latency), yet the
`cfg_if` below it now selects an 8-byte NEON group on little-endian aarch64, so trust the
code over that comment and the 2019 essays. Probing jumps groups by triangular numbers
(1, 2, 3, … groups) so a power-of-two table visits every group exactly once; load factor
is 7/8. Design notes:
https://github.com/rust-lang/hashbrown/blob/main/src/control/group/mod.rs ,
https://github.com/rust-lang/hashbrown/blob/main/src/raw.rs ,
https://faultlore.com/blah/hashbrown-tldr/ . Hasher choice and concurrent-map selection
are owned by rust-parallel-cache (its concurrent-maps reference).

## Mixed-precision crates: storage dtype ≠ compute dtype

The CPU inference stack converged on one rule — store narrow (f16/bf16/int8), compute wide
(f32/int32) — and the crate map follows it:

- **gemm 0.19** — f16 is a *default* feature; the core abstraction is literally mixed
  precision: `MixedSimd<f16, f16, f16, f32>` — f16 operands, **f32 accumulator** — at
  gemm-common/src/simd.rs:2078, plus a full-f16-accumulator variant at :2183 (both in
  published gemm-common 0.19.0). aarch64 microkernels compute native f16 FMA via an
  `asm!("fmla …")` shim named `vfmaq_f16` (gemm-common/src/simd.rs:1976) — **not** because
  that intrinsic is unstable: `core::arch::aarch64::vfmaq_f16` compiled and ran on stable
  rustc 1.99.1 (its stdarch attribute is `stdarch_neon_fp16`, stable since 1.94); the
  still-gated part of the f16 set is siblings like `vdupq_n_f16` (E0658,
  `stdarch_neon_f16`, rust#136306 — near-twin feature names). The shim's motive is
  undocumented in-source; read it as likely MSRV insurance, not a current-stability
  requirement. https://github.com/sarah-quinones/gemm
- **rten** — f16 weights are upconverted to f32 at load (`src/model/onnx_loader.rs`); int8
  GEMM dispatches to Arm dotprod (SDOT) / x86 AVX512-VNNI / AVX2 / WASM (rten-gemm). x86
  without VNNI saturates in VPMADDUBSW and may need 7-bit "range reduced" quantization, a
  correctness footgun, not just perf. Decision doc:
  https://github.com/robertknight/rten/blob/main/docs/quantization.md
- **half** — the f16/bf16 storage type with vectorized slice/vec conversions (runtime CPU
  detection needs its `std` feature); x86 F16C is conversion-only, aarch64 fp16 does full
  f16 arithmetic. https://docs.rs/half/latest/half/
- **candle** — the CPU backend stores F16/BF16 natively and dispatches F16 matmul to gemm;
  its k-quant kernels (Q4_K, Q6_K) reach SDOT and SMMLA (i8mm) through inline asm in
  `src/quantized/neon.rs`. https://github.com/huggingface/candle
- **burn-flex** — burn's CPU route (burn-ndarray 0.22.1's description marks it deprecated
  in favour of burn-flex, burn-cuda, burn-rocm, or burn-wgpu): native f16 via gemm, bf16 via
  f32 conversion, per-tensor/per-block symmetric quantization, SIMD dispatch via macerator
  [author-reported]. Upstreamed from the now-archived antimora/burn-flex into burn
  (PR tracel-ai/burn#4761); README:
  https://github.com/tracel-ai/burn/tree/main/crates/burn-flex

Measured backing for "store narrow" [local] (12 threads, DRAM-bound stream): f16 storage +
FCVT→f32 add ran at **1.82×** f32's element rate, bf16 1.62×, int8 3.44× — all variants
saturating ~95–118 GB/s, i.e. purely a bytes-per-element win. Kernel-side rules (conversion
costs, dotprod-default-on aarch64-apple-darwin, the vfmaq_f16 trap) live in
rust-simd-kernels.

## Workflow

### 1. Match the category to a crate

Quick-pick table (full tables, versions, download counts, and gotchas in the reference
files — text-side detail in `references/crates-text-parsing.md`, numeric/media in
`references/crates-numeric-media.md`):

| Category | First choice | Alternative / caveat |
|---|---|---|
| JSON parse+serialize | `simd-json` (one binary, runtime dispatch, MSRV 1.88) | `sonic-rs` (serde-shaped API survives; vendor bench is faster than simd-json, but compile-time SIMD — see golden rule) |
| Byte search | `memchr` (or free via `bstr`) | `regex` with literal-bearing patterns activates memchr/aho-corasick prefilters |
| Multi-pattern search | `aho-corasick` (Teddy auto-applies) | Teddy stops above 64 patterns; NEON + little-endian only on aarch64 |
| UTF-8 validation | `simdutf8` (`basic::from_utf8`) | `smoothutf8` for ≤32-byte **ASCII** inputs (portable build machine-checked against Unicode §3.9; vendor 2–5× over simdutf8 there); `simd_cesu8` for JNI/Modified UTF-8 (its SIMD path needs the nightly-only `nightly` feature); avoid `opt-level="z"` (kills inlining) |
| Crypto hashing | `blake3` (+`rayon` feature) | `blake2b_simd`/`blake2s_simd` (100% stable Rust, runtime detection; `halo2_proofs` and `rust-argon2` depend on it); not a password KDF |
| Non-crypto hashing | `xxhash-rust` (xxh3) — compile-time, BSL-1.0 | `highway` (keyed, runtime, NEON); `ahash` for hashmaps (AES only when compiled in) |
| Checksums | `crc32fast` (IEEE), `crc32c` (Castagnoli) | both runtime-dispatched incl. aarch64 CRC. **`crc-fast`** for any *other* CRC variant (README: >100 GiB/s for generic CRC-16/32/64, vendor; `aws-smithy-checksums` depends on it). Hidden: **`simd-adler32` (193M recent downloads) is already in your png stack** via fdeflate and miniz_oxide's `simd` feature |
| Symmetric crypto | RustCrypto `aes`/`chacha20`/`poly1305` | `aes` 0.9.4 runtime-scales AES-NI → AVX-512 VAES with zero build flags |
| Compression | `flate2` with the **opt-in** `zlib-rs` **and `runtime_detection`** features | `lz4_flex` (pure Rust, safe by default; only its non-default unsafe build beats C lz4 in its README); `zstd` (SIMD in C, C-side threading) |
| Base64/hex/UUID | `base64` ≥ 0.23 `Simd` engine (runtime AVX2/NEON); `base64-simd`/`uuid-simd` (Nugine); `faster-hex` 1.0 for hex (MSRV 1.95) | `json-escape-simd`/`escape-simd` for escaping; `encodify` (MIME-adjacent, young) |
| Integer parsing | `atoi_simd` | needs target-feature flags or falls back |
| Float parsing | **std `FromStr`** | `fast-float2` is algorithmic (Lemire), **not SIMD** — don't sell it as SIMD |
| HTTP parsing | `httparse` — already SIMD/SWAR by default | hidden `src/simd/` module; you likely need nothing |
| General text | `stringzilla` | `bytecount` for newline/codepoint counting (enable `runtime-dispatch-simd`) |
| CSV | `csv` (writer SIMD via memchr; reader scalar) | `simd-csv` — honest author caveat: gains are data-dependent |
| XML/HTML | `quick-xml` (memchr-accelerated scanning; scalar state machine) | no sanitizer with SIMD kernels turned up in a 2026-11-05 search |
| FFT | `rustfft` via `FftPlanner` (runtime cascade) | `phastft` (fearless_simd-based, unsafe-free, power-of-two) |
| Linear algebra | `faer` (pulp dispatch + private-gemm-x86) | **`matrixmultiply`** is the transparent-SIMD GEMM **ndarray and nalgebra already use** (check before adding a dependency); `simba` sits under nalgebra, parry, and rapier; blas-src+lapack-src `accelerate` on macOS; `apple-accelerate` (feature-rich, 228 downloads) |
| Fuzzy string search | `frizbee` (SIMD Smith-Waterman; vendor ~4× nucleo with typo resistance off, 20× on unicode; used by atuin and blink.cmp) | `sassy` (research code) |
| argmin/argmax | `argminmax` (one pass, no branches in the SIMD loop, used by Polars) | — |
| ML inference (CPU) | `rten` (rten-simd = stable multiversioning) | `candle` (CPU = gemm crate) |
| Game math | `glam` | `vek` on stable is autovectorized `repr(C)`, not a SIMD toolkit |
| Image codecs | `zune-jpeg` (via `image`) | `jxl-oxide` (runtime AVX2+FMA/NEON); `fast_image_resize` (note: flags a Rust 1.95/1.96 wasm32 LLVM regression, rust#157456) |
| AV1 encode | `rav1e` (bring NASM ≥ 2.14.02) | x86 SIMD is NASM asm, not Rust intrinsics |
| Audio decode | `symphonia` | its default `opt-simd` rides rustfft's SIMD, and its benchmark notes say decode speed depends heavily on auto-vectorization, so the compiler version matters; DSP companions: `audio-blocks` (planar/sequential/interleaved buffers for real-time use), `no_denormals` (FTZ/DAZ guard incl. aarch64 FPCR); kernel rules are in rust-simd-kernels' audio-DSP reference; sources: https://github.com/pdeljanov/Symphonia/blob/main/BENCHMARKS.md , https://github.com/neodsp/audio-blocks |
| Vector search | `turbovec` (young, single-maintainer) | no maintained second pick found; `hora` last released in 2021 |

### 2. Benchmark before adopting

Vendor perf numbers are vendor numbers — none were reproduced here (no x86 host; M3 Max
has no AVX2/AVX-512). Run a quick criterion A/B on the user's **own payload shapes**
before any migration:

- serde_json vs simd-json vs sonic-rs on representative documents (simd-json is
  API-invasive; sonic-rs constrains build flags — both costs need a measured win to
  justify).
- Include realistic sizes: memchr's memmem drops to Rabin-Karp on very small haystacks,
  so SIMD gains shrink there; simd-csv's README warns "sometimes you will only go as
  fast as scalar code".
- Regex-specific (full decision structure in `references/crates-text-parsing.md`
  § "Regex acceleration architecture"): literal prefilters are often worth one to two
  orders of magnitude but ping-pong at high false-positive rates; case-insensitive
  search can be *faster* than case-sensitive (ripgrep 0.485 s with `-i` vs
  1.221 s without on 3 GB, because folding feeds Teddy's multi-literal SIMD scan; case
  study: https://github.com/BurntSushi/ripgrep/discussions/2444); a shared `Regex`
  across threads can contend on small haystacks, so use `search_with` or clone per
  thread.
- Vendor figures to sanity-check against (all vendor-reported): sonic-rs twitter
  struct 827.74 µs vs simd_json 1.0872 ms vs serde_json 2.2895 ms (~2.8×, Xeon 8260);
  crc32fast 7314 MB/s vs 207 for the `crc` crate (an old README table: crc32fast 1.0.0
  vs crc 1.8.1); escape-simd JSON escaping 56.23 ns vs serde_json 111.65 ns (short
  strings, AVX2).

Benchmarking hygiene (noise bands, best-of-N, release-only) is owned by
**rust-superopt**'s measurement reference — apply it here, don't reinvent it.

### 3. Migrate

- JSON: follow `references/json-migration.md` — simd-json takes `&mut` input, ships
  its own Value types, and wants `prelude::*`; sonic-rs is near drop-in but
  build-flag-gated.
- flate2 → zlib-rs is a one-line feature swap — the cheapest win in this skill:
  `flate2 = { version = "1", default-features = false, features = ["zlib-rs", "runtime_detection"] }`.
- Keep the scalar crate as the oracle: parity-test the accelerated path against it on
  edge payloads (empty, tiny, adversarial quoting/escapes) before deleting it.

## Do NOT recommend (the premise-correction list)

Never file these under SIMD; correct the user's premise if they ask for them as
accelerated:

- **simdzone** — C, not Rust (NLnetLabs), and not on crates.io; a 2026-11-05 search
  found no SIMD DNS zone parser in Rust.
- **fast-float2 / lexical / fastdate** — algorithmic scalar (say "Lemire fast float
  parsing" where relevant). For SIMD date parsing, see the negative-results section.
- **ammonia / lol_html** — no arch code of their own. lol_html's speed is mainly
  streaming design, with `memchr` for some scanning; neither is a SIMD sanitizer.
- **rapidhash** — explicitly "no dependency on vectorized or cryptographic hardware
  instructions" (README).
- **`faster`** — abandoned (last release 0.5.2, 2021-03-25).
- **simdeez, magetypes, thermite** — excluded from Shnatsel's
  [2026 survey](https://shnatsel.github.io/state-of-simd-rust-2026/) as primarily
  AI-driven, which calls simdeez and thermite "disconcertingly buggy". The author
  discloses maintaining fearless_simd, so treat it as one informed opinion. Independent
  evidence: simdeez#131 (tests check ULP≤35, not ≤3.5) has been open since 2026-08-31.
  magetypes is drawing real downloads (295K), so expect users to ask.
- **varint-simd** — dormant since 2024-09, and the premise does not hold: prost's scalar
  decode is a fully unrolled loop split into 32-bit pieces (based loosely on protobuf
  C++'s `ReadVarint64FromArray`) running at 496.5M varint-decodes/s (1.74 GB/s input;
  encode 109.5M/s) [local, prost 0.14.4], and varint-simd's author prototyped it inside
  prost and found macrobenchmarks "mostly a wash"
  (https://github.com/tokio-rs/prost/issues/279). Fast varints are an encoding-layout
  question (delta/ZigZag/grouping), not a SIMD crate swap.
- **arrow2** — archived since 2024-02-27; polars-arrow is the descendant.
- **vek as a SIMD toolkit** — stable vek is `#[repr(C)]` scalar ops relying on
  autovectorization; real SIMD only on nightly + opt-in features. Treat as
  convenience 2D/3D math.
- **intel-mkl-src** (2022-stale) and **ispc** (~160 downloads/month, external ISPC
  toolchain + libclang) — niche; the ecosystem chose in-language portable SIMD.
- **`packed_simd_2`** — frozen nightly-only, last release 2022-06-01. Beware: the crate
  name **`packed_simd2` does not exist** on crates.io or docs.rs, so old posts citing it
  point at nothing. Redirect to wide/pulp/fearless_simd on stable.
- **The `aprender-*` family** — 73 crates as of 2026-11-05, 56 of them first published on
  2026-04-07 (574K combined recent downloads), with sweeping descriptions such as
  "Sovereign AI-grade distributed computing primitives". Unvetted here: do not adopt
  without reading sources.
- **`safe_arch` is not dead but is not for you** — alive (1.2.0, 2026-08-14, 90.6M
  downloads) and deliberately compile-time-only per its own README: fine as `wide`'s
  substrate, wrong pick for application code.

**Adoption evidence worth citing** (Cargo manifests via GitHub code search, 2026-11-05):
fearless_simd is a direct dependency of mullvad's VPN app, linebender/vello (`vello_common`),
DioxusLabs/blitz, ntsc-rs, and hayro; **`wide` ships in Anki** (fsrs-rs, the FSRS scheduler)
and kornia-rs; argminmax is in Polars; matrixmultiply is under ndarray. pulp shows up in
elodin and adobe/trustmark only through `Cargo.lock`, so as a transitive dependency.
**awesome-rust and awesome-simd list none of them**, so the live discovery channel is the
GitHub `topic:simd language:rust sort=updated` search, not the awesome lists. The
browser-scale tier (vendor-reported except the download counts, which are crates.io API
facts): **image-png is Chromium's default PNG decoder since M139** (SIMD checksums via
simd_adler32/crc32fast, SSE2-baseline kernels), **zune-jpeg is the `image` crate's JPEG
decoder since 0.25.0** (153M downloads), and **jxl-rs is the JPEG XL decoder in both
Chromium and Firefox** — detail and the sha2 hardware-feature check pattern in
`references/crates-numeric-media.md` § "Fleet deployment evidence".

## Negative results worth stating up front

These come from crates.io searches and source greps on 2026-11-05. They are search
results, not proofs of absence, so say "none found as of that date":

- **DNS zone parsing** — none found. simdzone is C; Rust needs FFI or patience.
- **URL parsing** — no pure-Rust SIMD kernels found (`url` and `fluent-uri` have no arch
  code; `sorug` is SWAR+memchr, 1★, too immature). `ada-url` 4.0.0 (362K downloads)
  reaches SSSE3/NEON through the bundled C++ Ada library.
- **HTML sanitization** — none found. ammonia is the scalar default; `bubble-bath`'s
  `simd` feature only turns on bytecount.
- **Date parsing** — mainstream crates are scalar (chrono, jiff, time, fastdate: no arch
  code), but SIMD RFC 3339 parsers exist: `packedtime-rs` 0.3.2 (195K downloads; SSE) and
  `rfc3339-fast` 0.3.0 (222 downloads; SSSE3/NEON). Both select SIMD at compile time.
- **Geometry** — `geo` has no arch code. That is not a rule for the category:
  `pathfinder_geometry` is built on `pathfinder_simd`, though its last release was 2020.

## Reference files

- `references/crates-text-parsing.md` — full parsing/serialization/text table with
  per-crate gotchas, dispatch models, versions/downloads; the Nugine codec family and
  its 2022 freeze; `base64` 0.23's SIMD engines; the Sept-2026 codec wave (faster-hex,
  escape-simd, encodify, base64-turbo); hidden SIMD in mainstream crates (httparse,
  quick-xml, csv); the negative-results detail; rows for smoothutf8, simd_cesu8, frizbee,
  sonic-number, simdutf, sliceslice, and the 2026 text wave; the no-SIMD-integer-formatting
  result with the Lemire/Champagne Gareau AVX-512 IFMA technique to port; regex
  acceleration architecture (prefilter value and the ping-pong failure mode, selection
  heuristics, case-insensitive-can-beat-case-sensitive, the regex 1.9.5 free-list
  contention fix and workarounds); Unicode/text-processing rules (ICU4X restartable
  slice-in/slice-out transforms, zerovec's ZeroMap-vs-HashMap trade, two-stage tries vs
  range tables, and the young normalization/case-fold crates simd-normalizer and xxutf-rs).
- `references/crates-numeric-media.md` — math/hashing/crypto/compression/media/ML
  crates (glam, faer, rustfft, blake3, RustCrypto, zlib-rs, zune-jpeg, rten-simd,
  turbovec, polars/arrow), the Apple Accelerate route, which crates bring their own
  rayon threading, and explicit-vector crates as dependency picks; hidden mainstream SIMD
  (simd-adler32 inside the png stack, matrixmultiply under ndarray, simba), crc-fast,
  blake2b_simd, gearhash, argminmax, fast_image_resize, vello_cpu, oxiblas, numkong
  (AMX/SME), cfavml, the safe_arch verdict, adoption evidence for the dispatch crates, and
  the awesome-lists discovery gap; fleet deployment evidence (image-png in Chromium M139,
  zune-jpeg in `image`, jxl-rs in Chromium and Firefox) plus the sha2 hardware-feature
  check pattern; the TLS provider tier (rustls' aws-lc-rs default since 0.23.0, the 0.2%
  crypto-microbench vs end-to-end lesson, the benchmark-equivalence trap) and the sha2
  backend matrix.
- `references/json-migration.md` — the serde_json → simd-json / sonic-rs migration in
  detail: API deltas, feature flags, allocator advice, buffer reuse, build-flag
  consequences, and what to benchmark.
