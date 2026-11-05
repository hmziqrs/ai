# Release flags per platform — desktop, Linux, Windows, WebAssembly

The release *profile* is platform-independent; the *codegen flags* are not.
Get the profile right once, then choose flags per target — usually via
per-target sections in `.cargo/config.toml`, never ad-hoc command lines.

Anything marked measured ran on an Apple M3 Max with rustc 1.99.1/LLVM 23.1.1 on
2026-11-05. Linux and Windows facts come from `rustc --print cfg --target`, docs,
and press reports, not from running on those systems. Re-check `rustc --print
cfg` and the feature trackers when you use them.

## The release profile (all platforms)

```toml
[profile.release]
opt-level = 3          # the default; LLVM vectorizes at 2 and 3 only (measured)
lto = "thin"           # "fat" builds slower; measure whether it pays for you
codegen-units = 1      # more inlining and vectorization across CGUs, slower builds
# panic = "abort"      # breaks catch_unwind and anything that relies on unwinding;
                       # opt in only when you know nothing unwinds
```

Three facts that save config lines (measured with `cargo build -v`):

- `[profile.bench]` inherits `[profile.release]`, so benches already get these
  settings. Add a bench section only to diverge, such as pinning `codegen-units`
  for A/B runs.
- With no debug info, Cargo already passes `-C strip=debuginfo`, so
  `strip = "debuginfo"` adds nothing. Set `debug = true` when you need symbols
  and line numbers for profiling.
- Cargo ignores `panic` for tests and benches, per the
  [Cargo reference](https://doc.rust-lang.org/cargo/reference/profiles.html#panic).

Two profile rules that bite SIMD work specifically:

- `opt-level = "s"/"z"` produced **zero** vector instructions in the
  measured probe, and `"z"` prevents inlining (simdutf8 documents this). For
  size-critical builds, do the size work downstream (wasm-opt, stripping) or
  lower `opt-level` only for cold packages with
  `[profile.release.package.<name>]`.
- `RUSTFLAGS` and config rustflags apply to every crate Cargo builds, so raising
  the baseline recompiles your dependencies to use it. The precompiled std stays
  at the target's baseline; rebuilding it needs nightly `-Zbuild-std`. Generic and
  inlined std code compiles in your crate, with your flags.

## x86_64: Linux vs Windows — the baseline decision

Target defaults differ (`rustc --print cfg --target <triple>`):
`x86_64-unknown-linux-gnu` is **SSE2 only**; `x86_64-pc-windows-msvc` adds SSE3
and CMPXCHG16B; `x86_64-apple-darwin` goes up to SSE4.1. The shippable options,
in order of increasing assumption about your users' CPUs:

1. **Default + runtime dispatch.** One binary, works everywhere, best kernels
   where available. This is the default answer. memchr and RustCrypto do it, and
   zlib-rs needs its `std` feature (`flate2`'s `runtime_detection`).
   `rust-simd-crates` owns the per-crate list.
2. **`-C target-cpu=x86-64-v2`** (SSE4.2 + POPCNT + CMPXCHG16B). Safe if your
   floor is Windows 11 24H2+, which press reports describe as blocking CPUs
   without SSE4.2/POPCNT. Windows 10 has no such floor.
3. **`-C target-cpu=x86-64-v3`** (AVX2 + BMI1/2 + FMA + LZCNT + MOVBE, among
   others). **RHEL 10 requires v3.** Ubuntu's plan for 26.04 LTS is v3 builds of
   all packages as an opt-in `amd64v3` variant, with plain amd64 still the
   baseline. So shipping only to RHEL 10 and its descendants, v3 is safe. For
   anything else, check the fleet: a VM only has it if the hypervisor exposes
   AVX2.
4. **`x86-64-v4`** (AVX-512 F/CD/BW/DQ/VL): rarely a whole-binary floor; use runtime
   dispatch for AVX-512 kernels instead. `pclmulqdq` is in neither v3 nor v4.

Verify a Linux machine's support with glibc 2.33+:
`/lib64/ld-linux-x86-64.so.2 --help | grep supported` lists the x86-64-v2/v3/v4
levels. `/proc/cpuinfo` flags work too (`avx2 bmi2 fma` are part of v3).
`x86_64-pc-windows-msvc` accepts the same `target-cpu` values (measured with
`--print cfg`).

```toml
# .cargo/config.toml — per-target flags, one section per shipped target
[target.x86_64-unknown-linux-gnu]
rustflags = ["-C", "target-cpu=x86-64-v3"]   # ONLY if the fleet justifies it
```

## macOS (aarch64-apple-darwin)

Measured with `rustc --print cfg`: the target **already enables `neon`,
`dotprod`, `fp16`, `aes`, `crc`, `rdm`, `sha2`, `sha3` by default**, so plain
`cargo build --release` auto-vectorizes u8·u8 dots to `udot.4s` on Apple Silicon
with zero flags. Always re-verify with `rustc --print cfg` rather than trusting a
blog post's feature list.

Absent from the default: **`i8mm`**. rustc's CPU tables have it from `apple-m2` on,
not on `apple-m1`, so enable `+i8mm` only with runtime detection or an
M2-or-later build. `sve` is absent even with `target-cpu=apple-m4`. Every M-series
CPU has the default set. On an M3 Max, `-C target-cpu=native` adds only `bf16`,
`bti`, and `i8mm`. Intel macOS is a shrinking deployment target; treat aarch64 as
the macOS that matters.

## WebAssembly — the one target with a *pipeline*, not just flags

Stability recap (full detail: rust-simd-kernels' stability matrix): wasm32 has **no
SIMD by default**; `simd128` and `relaxed-simd` are rustc target features you opt
into. Measured: `rustc --print cfg --target wasm32-unknown-unknown` shows no SIMD;
`-C target-feature=+simd128,+relaxed-simd` shows both, with no warning on stable.

### Engine support = your "fleet"

From [webassembly.org/features.json](https://webassembly.org/features.json),
fetched 2026-11-05:

| Feature | Chrome | Firefox | Safari | Node |
|---|---|---|---|---|
| `simd128` | 91 | 89 | **16.4** | 16.4 |
| `relaxed-simd` | 114 | **145** ([bug 1930192](https://bugzilla.mozilla.org/show_bug.cgi?id=1930192), fixed 2025-10-08) | **flag only** (`useWebAssemblyRelaxedSIMD`) | **21.0** (V8 11.8; Node 20 stays on V8 11.3) |

WebViews: no usable data. [Can I WebView](https://caniwebview.com/features/web-feature-wasm-simd-relaxed/)
shows `*` for WKWebView, Android WebView, and WebView2 on both features, so test
your target WebView before relying on either.

Adjacent wasm features users ask about, same source:

- **memory64**: Chrome 133 / Firefox 134 / Node 24, Safari only behind a flag
  (Technology Preview 251). SpiderMonkey measures a **10% to over 100% slowdown vs
  32-bit wasm** from bounds checks on every access: "The only reason to use
  Memory64 is if you actually need more than 4GB of memory"
  ([post](https://spidermonkey.dev/blog/2025/01/15/is-memory64-actually-worth-using.html)).
- **wide-arithmetic**: Phase 4, **on by default in no browser**: flags in Chrome,
  Safari, and Node (`--wasm-wide-arithmetic`), Nightly-only by default in Firefox.
  Some standalone runtimes ship it, such as Wasmer 7.1 and Wasmi 0.42. Rust added
  the target feature in [#132077](https://github.com/rust-lang/rust/pull/132077).

So: **`+simd128` is safe across current browsers and Node** (every one in the table
has shipped it since Safari 16.4), WebViews aside. **`+relaxed-simd` is not**,
because Safari stable still lacks it.

### Load-time failure (wasm has no runtime detection)

Wasm validates the whole module at **load time**: a `+simd128` module on an engine
without SIMD fails to load even if the SIMD code never runs, and there is no scalar
fallback inside the module. The wasm analogue of `is_x86_feature_detected!` is
**JS-side detection + dual builds**:

1. Build twice: `+simd128` and `+simd128,+relaxed-simd`.
2. Detect in JS with [wasm-feature-detect](https://github.com/GoogleChromeLabs/wasm-feature-detect),
   which calls `WebAssembly.validate` on a tiny module. Its `simd()` and
   `relaxedSimd()` both returned true on Node 24.19 (measured, 1.9.0). A worked
   example: [nickb.dev's SIMD library guide](https://nickb.dev/blog/authoring-a-simd-enhanced-wasm-library-with-rust/).
3. Instantiate the matching artifact.

### The release pipeline

Run end to end here for a crate named `mycrate`, with wasm-bindgen 0.2.129 and
binaryen 132. The `wasm-bindgen` CLI version must match the crate's dependency.

```sh
RUSTFLAGS="-C target-feature=+simd128" cargo build --release \
    --target wasm32-unknown-unknown
wasm-bindgen --target web target/wasm32-unknown-unknown/release/mycrate.wasm --out-dir pkg
wasm-opt -O3 -o pkg/mycrate_bg.wasm pkg/mycrate_bg.wasm
# relaxed variant: RUSTFLAGS="-C target-feature=+simd128,+relaxed-simd"
```

- wasm-opt reads the `target_features` section rustc emits, so no `--enable-*`
  flags were needed; relaxed instructions survived `-O3` without them. If that
  section has been stripped, wasm-opt rejects the module, and naming only
  `--enable-simd --enable-relaxed-simd` still failed because rustc's default
  bulk-memory operations were present. `--all-features` worked (all measured).
- `wasm-pack build --release` runs this chain for you. It now lives at
  [wasm-bindgen/wasm-pack](https://github.com/wasm-bindgen/wasm-pack) (0.15.1) and
  downloads a binaryen version fixed in its source, so pinning wasm-pack pins
  binaryen. Custom flags go under `[package.metadata.wasm-pack.profile.release]`.
  Not run here: the local binary is x86_64-only.
- Keep `opt-level = 3` in Rust and do size work in wasm-opt (`-Oz`, `--strip-debug`),
  because lowering Rust's opt-level kills vectorization.
- Targets: `wasm32-unknown-unknown` (web), `wasm32-wasip1`/`wasip2` (WASI), and
  [`wasm32v1-none`](https://doc.rust-lang.org/rustc/platform-support/wasm32v1-none.html)
  (Tier 2, no std, MVP plus `mutable-globals`) to force a portable floor when you
  cannot guarantee engines.

### The wasm "release cycle"

WebAssembly features arrive through *engines*, and engines ride different
clocks: Chrome and Firefox ship on roughly 4-week cadences; **Safari rides OS
updates** (annual major + point releases); Node and Deno pick up V8 later than
Chrome. For planning, track [webassembly.org/features](https://webassembly.org/features/)
and read WebKit's Technology Preview release notes for what Safari will ship next.
A feature "in Chrome" is not "on the web" until Safari catches up or you dual-build.

## Decision table

| You ship to... | Flags | SIMD dispatch strategy |
|---|---|---|
| Linux, mixed/unknown fleet | default | `is_x86_feature_detected!` runtime dispatch |
| Linux, RHEL 10 and descendants only | `-C target-cpu=x86-64-v3` | optional (baseline has AVX2) |
| Windows 11 24H2+ only | `x86-64-v2` reasonable | runtime dispatch still safer |
| macOS only | defaults (already rich) | optional `+i8mm` with detection |
| The general web | `+simd128` | none possible; the module fails to load without SIMD |
| Web, best-perf variant | dual build | JS `WebAssembly.validate` + pick module |
| Embedded/small engines | `wasm32v1-none` | none; MVP floor |

Sources: [RHEL 10's v3 requirement, via SUSE's client docs](https://documentation.suse.com/multi-linux-manager/5.1/en/docs/client-configuration/clients-rocky.html)
(Red Hat's own docs refused automated fetches),
[Ubuntu's amd64v3 plan](https://www.omgubuntu.co.uk/2025/11/ubuntu-amd64v3-x86-64-v3-support),
[Windows 11 24H2 SSE4.2 block](https://www.neowin.net/news/microsoft-adds-sse42-to-the-list-of-compatibility-blocks-in-windows-11/)
(press report, no Microsoft document found),
[webassembly.org/features.json](https://webassembly.org/features.json),
[Node release index](https://nodejs.org/dist/index.json) for V8 versions.
