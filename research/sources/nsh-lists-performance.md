# Sources: nsh-lists-performance

## Provenance
- Compiled and run on `nsh` 0.4.0 (`e626a8d`) on 2026-11-06.
- Trace output (`perf event js: 90µs`, `perf commit: 35 ops, 18µs (list js 0µs), 1 mount items, 212 nodes`) and recycling failure (`Post 108`) measured on `nsh` 0.4.0.
- Manual clock timing comparison: 13.7 s on system clock vs 18 ms on manual clock.

## External URLs
- NSH Lists guide (recycling, props, chat, paging, viewability): https://nsh.dev/docs/lists.md
- NSH Lists guide — how recycling works: https://nsh.dev/docs/lists.md#how-recycling-works
- NSH Performance guide (the six rules, `--trace`, `--fps`): https://nsh.dev/docs/performance.md
- NSH Testing guide (trace output, mount items, CI): https://nsh.dev/docs/testing-and-trace.md
- NSH Testing guide — tracing with `--trace`: https://nsh.dev/docs/testing-and-trace.md#tracing-with---trace
- NSH Architecture (threads and commits): https://nsh.dev/docs/architecture.md
- NSH Animation guide (`diffClamp`, `scrollValue`): https://nsh.dev/docs/animation.md
- NSH List element reference: https://nsh.dev/elements/list.md
- Official `nsh` skill (non-negotiables on virtualized lists): https://github.com/longbridge/nsh/tree/main/skills/nsh
