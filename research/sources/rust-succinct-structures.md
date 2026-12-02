# rust-succinct-structures — Sources & Verification

## Verification notes
- Space, allocation, and behaviour checks measured on Apple M3 Max, `rustc` 1.99.1, 2026-11-05: `roaring` 0.12.0, `croaring` 2.9.0, `sucds` 0.11.0, `vers-vecs` 1.10.2, `sux` 0.15.4, `ph` 0.11.0, `phf` 0.14.0, `artmap` 0.8.0, `art` 1.0.0, `fm-index` 0.3.1, `lindel` 0.1.1, `morton-encoding` 2.0.1.
- Single-thread release timings: `rustc` 1.98.1 with `roaring` 0.11.5 and `sucds` 0.9.1 (2026-10-02), and `rustc` 1.99.1 with `roaring` 0.12.0 and `sucds` 0.11.0 on uniform-random data.

## URLs
- Chambi, Lemire, Kaser, Godin, "Better bitmap performance with Roaring bitmaps": https://arxiv.org/abs/1402.6407
- Roaring format specification: https://github.com/RoaringBitmap/RoaringFormatSpec
- Real Roaring Datasets corpus: https://github.com/RoaringBitmap/real-roaring-datasets
- Leis, Kemper, Neumann, "The Adaptive Radix Tree" (ICDE 2013): https://db.in.tum.de/~leis/papers/ART.pdf
- Jaz, "An entire Social Network in 1.6GB (GraphD Part 2)": https://jazco.dev/2024/04/20/roaring-bitmaps/
- Voultapher, sort-research-rs robustness table: https://github.com/Voultapher/sort-research-rs/blob/main/writeup/unreasonable/text.md
- `roaring-rs`: https://github.com/RoaringBitmap/roaring-rs
- `croaring-rs`: https://github.com/RoaringBitmap/croaring-rs
- `sucds`: https://github.com/kampersanda/sucds
- `vers-vecs`: https://github.com/Cydhra/vers
- `sux-rs`: https://github.com/vigna/sux-rs
- `rust-phf`: https://github.com/rust-phf/rust-phf
- `ph` (`bsuccinct-rs`): https://github.com/beling/bsuccinct-rs
- `artmap`: https://github.com/surrealdb/artmap
- `fm-index`: https://github.com/ajalab/fm-index
- `lindel`: https://github.com/DoubleHyphen/lindel
- `morton-encoding`: https://github.com/DoubleHyphen/morton-encoding
- `regex-automata`: https://github.com/rust-lang/regex/tree/master/regex-automata
