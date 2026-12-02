# Sources: nsh-host-embedding

## Provenance
- TSX, Swift, Java, and macOS Rust samples type-checked against `nsh` 0.4.0 (`e626a8d`) and its shipped frameworks on 2026-11-06; TSX tests ran.
- Error codes (`ERR_ACCESS_DENIED`, `ERR_NSH_HOST_ERROR`, `ERR_FEATURE_UNAVAILABLE_ON_PLATFORM`, `ETIMEDOUT`) measured on `nsh` 0.4.0.
- Kotlin, GPUI, and web samples were not compiled during verification.

## External URLs
- NSH iOS guide (framework, `NshAppView`, channel, theme overrides): https://nsh.dev/docs/ios.md
- NSH Android guide (`NshView`, channel, activity setup): https://nsh.dev/docs/android.md
- NSH Android guide — activity setup: https://nsh.dev/docs/android.md#activity-setup
- NSH macOS guide (embedding in a Mac app): https://nsh.dev/docs/macos.md#embedding-in-a-mac-app
- NSH GPUI guide (embedding in a GPUI app): https://nsh.dev/docs/gpui.md#embedding-in-a-gpui-app
- NSH Web guide (`createPlayer` and host functions): https://nsh.dev/docs/web.md
- NSH Native Components guide (props, events, commands, rules): https://nsh.dev/docs/native-components.md
- NSH Sandbox and capabilities (`host` grants): https://nsh.dev/docs/sandbox-and-capabilities.md
- NSH Testing guide (playing the host app): https://nsh.dev/docs/testing-and-trace.md#playing-the-host-app
- NSH source at v0.4.0 (`NativeShell.swift`, `NshView.java`): https://github.com/longbridge/nsh/tree/v0.4.0/crates
