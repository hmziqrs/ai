# Sources: nsh-signed-delivery

## Provenance
- Every `nsh` CLI command run end to end on `nsh` 0.4.0 (`e626a8d`) on 2026-11-06; CLI output and error messages captured from those runs.
- Swift and Java samples type-checked against shipped frameworks; no package loaded on a physical device.
- Note: `nsh/updater` and `nsh update-manifest` exist on `main` and are not in `0.4.0`.

## External URLs
- NSH Signed Packages (keys, publish, verify, revoke, rollback, re-signing, checklist): https://nsh.dev/docs/signed-packages.md
- NSH Sandbox and Capabilities (limits, hardening, capabilities, grants, refusals): https://nsh.dev/docs/sandbox-and-capabilities.md
- NSH Backward Compatibility (promise and enforcement): https://nsh.dev/docs/compatibility.md
- NSH CLI reference (signing commands): https://nsh.dev/docs/cli.md
- NSH iOS guide (`NshTrust`, `NshLimits`): https://nsh.dev/docs/ios.md#signed-packages
- NSH Android guide (`NshTrust`, `setLimits`): https://nsh.dev/docs/android.md#signed-packages
- NSH GPUI guide (verify first and accept later): https://nsh.dev/docs/gpui.md#embedding-in-a-gpui-app
- NSH source at v0.4.0 (`NativeShell.swift`, `NshTrust.java`): https://github.com/longbridge/nsh/tree/v0.4.0/crates
- `longbridge/nsh-compat` (frozen compatibility records): https://github.com/longbridge/nsh-compat
- Official `nsh` skill: https://github.com/longbridge/nsh/tree/main/skills/nsh
