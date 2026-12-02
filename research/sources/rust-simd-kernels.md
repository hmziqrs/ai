# rust-simd-kernels — extracted sources and provenance

## Provenance & verification notes
- Compiler/platform baseline: rustc 1.98.1 / 1.99.1 stable / LLVM 23.1.1, nightly 1.100–1.101.0 (2026-10-31), toolchain sweeps 1.72–1.98, verified 2026-09-28 and 2026-11-05 on Apple M3 Max (macOS 27); x86_64 results cross-compiled asm.
- Survey/community sources: Shnatsel's "The state of SIMD in Rust" 2025 & 2026 follow-up (2026-09-25), r/rust 2025 survey thread (46-comment recovery, could not be re-fetched 2026-11), HN threads (2025-11-06), crates.io API data (2026-11-05).
- Microarchitecture tables: uops.info (re-read 2026-11-05), Agner Fog `microarchitecture.pdf` (updated 2026-05-23, Zen 4 ch. 24, Zen 5 ch. 25), Dougall Johnson Firestorm/Icestorm tables (M1/A14 only), Chips and Cheese (Lion Cove, Skymont, Zen 5 AVX-512), Intel ORM 248966-051US (Oct 2026), AMD Zen 5 SOG PUB 58455 Rev. 1.00, Arm Neoverse V3 SOG (Arm N3/V2 transcribed earlier; developer.arm.com returned 403 in 2026-11).
- Local measurements `[local]`: Apple M3 Max (`dot::<4>`, `dot::<64>`, `udot.4s`, `f16` `vfmaq_f16` vs `vdupq_n_f16` on 1.99.1, `f16`/`bf16`/`int8` DRAM stream on 12 threads, `corsix/amx` suite exit=0 on M3 Max / macOS 27).
- Third-party / vendor-reported figures: Quince trading-engine (0xItsss), MonetDB/X100 (CIDR 2005), Sompolski et al. (DaMoN 2011), DuckDB, WebGPU GEMM / ISPC SDF, Modal CUDA launch, `ipnsort` (Voultapher), Cloudflare WAF & PicoHTTPParser, Quickwit range-filter & tantivy sorted-block, RustFFT 5.0 (ejmahler), Krzikalla CFD (CppCon 2024), yugr C++Russia 2026, `casefold`, `serde_json` SWAR, `amx-rs` (M4 Pro VM), LIBXSMM SME (M4), `cpal` PR #1033 (merged 2025-11-13, `cpal` 0.18.2 on 2026-11-05), Steam Oct 2026 & Firefox 2025/2026 hardware surveys, WebAssembly `features.json` (2026-11-05).

## URLs from SKILL.md
- Quince trading-engine post-mortem (0xItsss): https://habr.com/ru/articles/1064622/
- MonetDB/X100 paper (Boncz et al., CIDR 2005): https://www.cidrdb.org/cidr2005/papers/P19.pdf
- Vectorized vs compiled query execution (Sompolski et al., DaMoN 2011): https://cse.hkust.edu.hk/damon2011/proceedings/p5-sompolski.pdf
- DuckDB vector internals: https://duckdb.org/docs/current/internals/vector.html
- WebGPU GEMM arithmetic intensity: https://ayoob.ai/blog/webgpu-matrix-multiplication-gemm-arithmetic-intensity
- ISPC vs compute shaders: https://bhavana.io/bridging-the-cpu-gpu-divide-experimenting-with-ispc-and-compute-shaders/
- Modal GPU launch overhead: https://modal.com/gpu-glossary/perf/overhead
- CubeCL: https://github.com/tracel-ai/cubecl
- wgpu Limits: https://docs.rs/wgpu/latest/wgpu/struct.Limits.html
- WGSL spec: https://www.w3.org/TR/WGSL/
- NVIDIA cuda-rust: https://github.com/NVIDIA/cuda-rust
- half docs: https://docs.rs/half/latest/half/
- rten quantization docs: https://github.com/robertknight/rten/blob/main/docs/quantization.md
- gemm simd.rs: https://github.com/sarah-ek/gemm/blob/main/gemm-common/src/simd.rs
- ipnsort introduction: https://github.com/Voultapher/sort-research-rs/blob/main/writeup/ipnsort_introduction/text.md
- lomcyc partition: https://github.com/Voultapher/sort-research-rs/blob/main/writeup/lomcyc_partition/text.md
- Intel ORM 248966-051US: https://cdrdv2.intel.com/v1/dl/getContent/671488
- Arm Neoverse V3 SOG: https://documentation-service.arm.com/static/6734eb2627eda361ad4da4f4

## URLs from references/audio-dsp.md
- audio-blocks: https://github.com/neodsp/audio-blocks
- Symphonia discussion #294: https://github.com/pdeljanov/Symphonia/discussions/294
- fundsp denormal.rs: https://github.com/SamiPerttu/fundsp/blob/master/src/denormal.rs
- CamillaDSP biquad.rs: https://github.com/HEnquist/camilladsp/blob/master/src/filters/biquad.rs
- no_denormals: https://github.com/Sin-tel/no_denormals
- rustc issue #123123 (FP mode UB): https://github.com/rust-lang/rust/issues/123123
- Real-time safe multi-threaded DAW audio: https://edwloef.github.io/posts/real-time-safe-multi-threaded-daw-audio/
- cpal PR #1033: https://github.com/RustAudio/cpal/pull/1033

## URLs from references/autovectorization.md
- yugr rust-slides: https://github.com/yugr/rust-slides
- LLVM Vectorizers.md: https://raw.githubusercontent.com/llvm/llvm-project/main/llvm/docs/Vectorizers.md
- Peter Cordes multiple accumulators: https://stackoverflow.com/a/45114487
- Peter Cordes recurrence stride: https://stackoverflow.com/a/72333152
- Peter Cordes search loops: https://stackoverflow.com/a/73119184
- casefold Habr article: https://habr.com/en/articles/1069620/
- yugr GCC if-conversion: https://stackoverflow.com/a/63008805
- AVX-512 masked FP ops: https://stackoverflow.com/a/76684234
- Intrinsic wrapper non-inlining: https://stackoverflow.com/a/71806693
- rust-lang internals t/17315 (Piledriver AVX): https://internals.rust-lang.org/t/17315
- Agner Fog blog 285: https://www.agner.org/optimize/blog/read.php?i=285
- matklad Min-of-Three Part 2: https://matklad.github.io/2017/03/18/min-of-three-part-2.html
- matklad Min-of-Three Part 1: https://matklad.github.io/2017/03/12/min-of-three.html
- serde_json SWAR Habr article: https://habr.com/en/articles/838404/
- Java JEP 529 (Vector API): https://openjdk.org/jeps/529
- Go issue #80857: https://github.com/golang/go/issues/80857
- CGO 2026 OML-vect: https://2026.cgo.org/details/cgo-2026-papers/29/Enabling-Automatic-Compiler-Driven-Vectorization-of-Transformers

## URLs from references/hardware-costs.md
- Agner Fog microarchitecture.pdf: https://www.agner.org/optimize/microarchitecture.pdf
- uops.info VFMADD231PS_ZMM: https://uops.info/html-instr/VFMADD231PS_ZMM_ZMM_ZMM.html
- uops.info VMOVUPS_YMM_M256: https://uops.info/html-instr/VMOVUPS_YMM_M256.html
- uops.info VPERMD_YMM: https://uops.info/html-instr/VPERMD_YMM_YMM_YMM.html
- uops.info VHADDPS_YMM: https://uops.info/html-instr/VHADDPS_YMM_YMM_YMM.html
- uops.info VMOVUPS_M512_ZMM: https://uops.info/html-instr/VMOVUPS_M512_ZMM.html
- Chips and Cheese Skymont: https://old.chipsandcheese.com/2024/10/03/skymont-intels-e-cores-reach-for-the-sky/
- Chips and Cheese Lion Cove: https://chipsandcheese.com/2024/09/27/lion-cove-intels-p-core-roars/
- Chips and Cheese Zen 5 AVX-512: https://chipsandcheese.com/2025/03/zen-5s-avx-512-frequency-behavior/
- Peter Cordes port 5 / vprolq: https://stackoverflow.com/a/47656883
- vpblendvb Gracemont: https://stackoverflow.com/a/77713554
- 512-bit alignment Skylake-X: https://stackoverflow.com/a/32612833
- Dougall Johnson Firestorm SIMD: https://dougallj.github.io/applecpu/firestorm-simd.html
- Dougall Johnson Firestorm: https://dougallj.github.io/applecpu/firestorm.html
- AMD Zen 5 SOG 58455: https://docs.amd.com/v/u/en-US/58455_1.00
- Intel ORM 248966-051US: https://cdrdv2.intel.com/v1/dl/getContent/671488
- Arm Neoverse V3 SOG: https://documentation-service.arm.com/static/6734eb2627eda361ad4da4f4
- Krzikalla CppCon 2024 CFD: https://github.com/CppCon/CppCon2024/blob/main/Presentations/Vectorizing_a_CFD_Code_With_stdsimd_Supplemented_by_Transparent_Loading_and_Storing.pdf

## URLs from references/intrinsics.md
- Peter Cordes hadd: https://stackoverflow.com/a/49943540
- Peter Cordes hsum outside loop: https://stackoverflow.com/a/35270026
- jsgroth AVX2 dot product: https://jsgroth.dev/blog/posts/trying-to-make-a-loop-auto-vectorize/
- Geoff Langdale PMOVMSKB on NEON: https://branchfree.org/2019/04/01/fitting-my-head-through-the-arm-holes-or-two-sequences-to-substitute-for-the-missing-pmovmskb-instruction-on-arm-neon/
- m03r fail2ban: https://habr.com/ru/articles/668634/
- Intel ORM 248966-051US: https://cdrdv2.intel.com/v1/dl/getContent/671488
- AMD Zen 5 SOG 58455: https://docs.amd.com/v/u/en-US/58455_1.00
- Yaroshevskiy Advanced SIMD Algorithms in Pictures: https://denisyaroshevskiy.github.io/presentations/dyaroshev_presentations/conference_talks/advanced_simd_algorithms_in_pictures.html
- vpermd Intel docs (felixcloutier): https://www.felixcloutier.com/x86/vpermd:vpermw
- AVX2+BMI2 compress SO: https://stackoverflow.com/a/36951611
- SSE2 compress SO: https://stackoverflow.com/a/36965322
- Yaroshevskiy std::remove SO: https://stackoverflow.com/a/61431303
- AVX-512 compress SO: https://stackoverflow.com/a/36949618
- Movemask inverse SO: https://stackoverflow.com/a/36491672
- Geoff Langdale bits to indexes: https://branchfree.org/2018/05/22/bits-to-indexes-in-bmi2-and-avx-512/
- mod_poppo GHC-NCG SIMD notes: https://zenn.dev/mod_poppo/articles/simd-implementation
- benchmarks-game fasta-rust-7: https://salsa.debian.org/benchmarksgame-team/benchmarksgame/-/blob/master/public/program/fasta-rust-7.html
- yua134 montecarlo-pi: https://zenn.dev/yua134/articles/montecarlo-pi
- Quince rolling indicators: https://habr.com/ru/articles/1064622/
- Cloudflare WAF offset tables: https://blog.cloudflare.com/making-waf-ai-models-go-brr
- Cloudflare PicoHTTPParser AVX2: https://blog.cloudflare.com/improving-picohttpparser-further-with-avx2/
- chunkofcoal SIMD CSV NEON: https://chunkofcoal.com/posts/simd-csv/
- Quickwit SIMD range filter: https://quickwit.io/blog/simd-range
- Quickwit sorted-block search: https://quickwit.io/blog/search-a-sorted-block
- RustFFT SIMD architecture: https://users.rust-lang.org/t/exploring-rustffts-simd-architecture/53780
- RustFFT 5.0 announcement: https://users.rust-lang.org/t/rustfft-5-0-0-experimental-1-now-faster-than-fftw/53049

## URLs from references/portable-simd.md
- archmage intrinsics browser: https://imazen.github.io/archmage/intrinsics/
- archmage repo: https://github.com/imazen/archmage
- portable-simd #364: https://github.com/rust-lang/portable-simd/issues/364
- portable-simd #493: https://github.com/rust-lang/portable-simd/issues/493
- portable-simd #483: https://github.com/rust-lang/portable-simd/issues/483
- Shnatsel swizzle_dyn: https://shnatsel.github.io/improving-std-simd-swizzle-dyn/
- Go SIMD issue #73787: https://github.com/golang/go/issues/73787
- Go SIMD issue #78902: https://github.com/golang/go/issues/78902
- .NET Vector<T>: https://learn.microsoft.com/en-us/dotnet/api/system.numerics.vector-1
- Java JEP 448: https://openjdk.org/jeps/448
- ISPC docs: https://ispc.github.io/ispc.html
- .NET 9 perf improvements: https://devblogs.microsoft.com/dotnet/performance-improvements-in-net-9/
- ISPC perf guide: https://ispc.github.io/perfguide.html
- Java JEP 338: https://openjdk.org/jeps/338
- Java JEP 537: https://openjdk.org/jeps/537

## URLs from references/stability-matrix.md
- WebAssembly features.json: https://raw.githubusercontent.com/WebAssembly/website/main/features.json
- SpiderMonkey Memory64: https://spidermonkey.dev/blog/2025/01/15/is-memory64-actually-worth-using.html
- WebAssembly wide-arithmetic: https://github.com/WebAssembly/wide-arithmetic/blob/main/proposals/wide-arithmetic/Overview.md
- Windows 11 24H2 SSE4.2 (Tom's Hardware): https://www.tomshardware.com/software/windows/microsoft-updates-windows-11-24h2-requirements-cpu-must-support-sse42-or-the-os-will-not-boot
- RHEL 10 x86-64-v3: https://access.redhat.com/solutions/7066628
- Ubuntu amd64v3: https://discourse.ubuntu.com/t/introducing-architecture-variants-amd64v3-now-available-in-ubuntu-25-10/71312
