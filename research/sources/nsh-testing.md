# Sources: nsh-testing

## Provenance
- Samples ran on `nsh` 0.4.0 (`e626a8d`) on 2026-11-06.
- Confirmed on `nsh` 0.4.0:
  - Stubbed request to undeclared host fails with `ERR_ACCESS_DENIED`.
  - `open` `host.handlers` parameter requires explicit type annotation to pass `nsh check`.
  - Rust `Headless::start` requires initial `wait_for` before querying `id:new-todo`.

## External URLs
- NSH Testing guide (headless runs, steps, selectors, clocks, real platforms, CI): https://nsh.dev/docs/testing-and-trace.md
- NSH Testing guide — what headless runs play of the platform: https://nsh.dev/docs/testing-and-trace.md#what-headless-runs-play-of-the-platform
- NSH CLI reference (`nsh test` flags): https://nsh.dev/docs/cli.md
- NSH Building with Rust (testing a Rust root): https://nsh.dev/docs/rust.md#testing
- NSH Sandbox and capabilities (tests run under declaration): https://nsh.dev/docs/sandbox-and-capabilities.md
- Official `nsh` skill (verification loop and Rust testing reference): https://github.com/longbridge/nsh/tree/main/skills/nsh
- NSH installation docs (referenced in CI comment): https://nsh.dev/docs/installation
