# Codegen Inspection & Whole-Binary Tooling

| Question | Tool |
|---|---|
| Did this function vectorize / what asm ships? | `cargo-show-asm` (`cargo asm`) |
| *Why* didn't LLVM vectorize/optimize this? | `-C remark=loop-vectorize` or `cargo-remark` |
| Static throughput estimate of a kernel | `llvm-mca` (via `cargo asm --mca`) |
| Squeeze whole binary without touching code | PGO (`cargo-pgo`), then BOLT (Linux) |

## cargo-show-asm
Works on stable Rust, defaults to release:
`cargo asm --lib kern_sum --rust` (interleaves source) or `cargo asm --lib kern_sum --mca`.
Key flags: `--lib|--bin|--test|--bench|--example`, `--release|--dev|--profile`, `--rust`, `--intel|--att`, `--llvm`, `--mir`, `--wasm`, `--mca` + `-M/--mca-arg`, `--target`, `--target-cpu`, `--native`, `--everything`, `--json`.
- Look for `vaddps`/`vmulps`/`vfmadd*` (x86) or `add.4s`/`fmla` (aarch64).
- **No automatic FMA contraction**: `a*b+c` emits separate mul+add; use `f32::mul_add` or `algebraic_mul`+`algebraic_add` (stable 1.98+). Without `+fma`, `mul_add` calls libm `fmaf`.
- If piping `cargo asm` to standalone `llvm-mca`, strip `.cfi_*` lines and `--rust` non-comment source lines, or just pass `--mca`.

## LLVM optimization remarks
Multi-CGU builds go through thin-local LTO and print **0 remarks** by default. Force single CGU or disable LTO:
```sh
RUSTFLAGS="-C remark=loop-vectorize -C debuginfo=1" \
  CARGO_PROFILE_RELEASE_CODEGEN_UNITS=1 cargo build --release
# or CARGO_PROFILE_RELEASE_LTO=off
```
- Filter per pass (`loop-vectorize`, not `all`). Rustc has no `-Rpass` flag.
- `cargo-remark` renders remarks as HTML (`cargo remark build`; needs nightly `-Zremark-dir` + single CGU).
- Remarks are diagnostic; always confirm final codegen in shipping-profile `cargo asm`.

## Hand-driving rustc & llvm-mca
- Small leaf `pub` fns inline cross-crate at `opt-level=3` and vanish from `cargo asm` (`Can't find any items`). Mark `#[inline(never)]` or `#[unsafe(no_mangle)]` (bare `#[no_mangle]` is an error on edition 2024).
- `rustc --emit=asm` with no CGU count forces 1 CGU; `-C codegen-units=16 --emit=asm --out-dir d` emits 16 `.s` files. `--emit=llvm-ir` lets you spot `<N x f32>` vectors quickly.
- `llvm-mca` models pipeline throughput only (not fetch/decode, branches, caches). On macOS, use Homebrew LLVM:
```sh
export PATH="/opt/homebrew/opt/llvm/bin:$PATH"
cargo asm --lib kern_sum --mca
```
Cross-arch: `-M -mtriple=x86_64 -M -mcpu=haswell`. Use `uiCA` on Intel for more accurate basic-block simulation.

## PGO & BOLT
Preferred PGO workflow (`rustup component add llvm-tools`):
```sh
cargo pgo build && ./target/<triple>/release/<bin> && cargo pgo optimize
```
Raw flags for CI (note: **absolute paths** required; `--target` isolates build scripts; `LLVM_PROFILE_FILE` goes on the workload run, not `cargo build`; `RUSTFLAGS` replaces `.cargo/config.toml` flags):
```sh
HOST=$(rustc -vV | sed -n 's/^host: //p')
PROFDATA="$(rustc --print sysroot)/lib/rustlib/$HOST/bin/llvm-profdata"
PGO_DIR="$PWD/pgo-data"
rm -rf "$PGO_DIR"
RUSTFLAGS="-C profile-generate=$PGO_DIR" cargo build --release --target "$HOST"
"./target/$HOST/release/myapp"
"$PROFDATA" merge -o "$PGO_DIR/merged.profdata" "$PGO_DIR"
RUSTFLAGS="-C profile-use=$PGO_DIR/merged.profdata" cargo build --release --target "$HOST"
```
- In `.cargo/config.toml`, put flags under `[target.<triple>]`, not `[build]`, or `cargo-pgo` overrides them.
- **BOLT** (~2–5% on top of PGO, **Linux ELF only**; use Docker/Linux CI from macOS): requires `-C link-args=-Wl,-q` (`cargo pgo bolt build --with-pgo` → run → `cargo pgo bolt optimize --with-pgo`, or `llvm-bolt <exe> -instrument -o <exe>.inst` → run → `merge-fdata *.fdata > combined.fdata` → `llvm-bolt <exe> -o <exe>.bolt -data=combined.fdata`). Validate PGO/BOLT gains in production telemetry; synthetic `wrk` gains don't always transfer.

## UB detection (before shipping unsafe hot paths)
- **Miri**: `cargo +nightly miri test` (supports `core::simd` and x86 intrinsics through AVX2; pass `RUSTFLAGS="-Ctarget-feature=+avx2"`). Correctness only, never throughput.
- **Sanitizers** (nightly, pass `--target`):
  - ASan: `RUSTFLAGS=-Zsanitizer=address cargo +nightly run --target aarch64-apple-darwin`
  - TSan (needs `-Zbuild-std`): `RUSTFLAGS=-Zsanitizer=thread cargo +nightly run -Zbuild-std --target aarch64-apple-darwin`
  - MSan (Linux/FreeBSD only, needs `-Zbuild-std`): run in Linux CI from macOS.
- **Concurrency**: `loom` (exhaustive) or `shuttle` (randomized) for lock-free atomics.
- **Superoptimizers**: Souper is archived, STOKE dormant; `egg`/`egglog`/Herbie are research e-graph tools, not routine Rust workflow tools.
