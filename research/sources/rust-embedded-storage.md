# rust-embedded-storage — Sources & Verification

## Verification notes
- Checked against crate source on 2026-11-05: `fjall` 3.1.13 (`lsm-tree` 3.1.10), `redb` 4.4.0, `heed` 0.23.1, `rusqlite` 0.41.1 (bundled SQLite 3.54.1), LMDB 1.0.3 (`lmdb-master-sys` 0.2.6).
- Local checks on Apple M3 Max, `rustc` 1.99.1: API compiles, default values, and crash recovery after `std::process::abort()` (power loss NOT tested).
- Cross-engine benchmark numbers from redb's author (Ryzen 9950X3D + Samsung 9100 PRO NVMe); fjall 3.0 benchmarks published as chart images only.
- Provenance: LMDB 1.0 (2026-06-30, 1.0.3); ITS#10236 open since 2024-07 targeting LMDB 1.1.0; sled 0.34.7 (2021) + HYTRADBOI 2025 talk.

## URLs
- redb benchmarks: https://github.com/cberner/redb#benchmarks
- fjall 3.0 release post: https://fjall-rs.github.io/post/fjall-3/
- fjall LSM leveling post: https://fjall-rs.github.io/post/lsm-leveling/
- fjall bloom filter hash sharing (SHaMBa): https://fjall-rs.github.io/post/bloom-filter-hash-sharing/
- sled known issues & warnings: https://github.com/spacejam/sled#known-issues-warnings
- FractalBits: https://github.com/fractalbits-labs/fractalbits-main
- redb-turbo fork: https://github.com/russellromney/redb-turbo
- SQLite WAL mode: https://www.sqlite.org/wal.html
- SQLite `PRAGMA synchronous`: https://www.sqlite.org/pragma.html#pragma_synchronous
- LWN "PostgreSQL's fsync() surprise" (2018): https://lwn.net/Articles/752063/
- USENIX ATC '20 Rebello et al. (cited by fjall `Error::Poisoned`): https://www.usenix.org/system/files/atc20-rebello.pdf
- CMU CIDR 2022 "Are You Sure You Want to Use MMAP…?": https://db.cs.cmu.edu/mmap-cidr2022/
- Howard Chu's reply (2024): https://www.symas.com/post/are-you-sure-you-want-to-use-mmap-in-your-dbms
- OpenLDAP ITS#10236 (LMDB `mdb_page_alloc` fragmentation): https://bugs.openldap.org/show_bug.cgi?id=10236
