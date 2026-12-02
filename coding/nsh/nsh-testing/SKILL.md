---
name: nsh-testing
description: "Write fast, deterministic NSH tests with nsh test and nsh_testing: selectors, network and storage stubs, manual clocks, host simulation, real-platform targets, and CI. Use when adding or fixing NSH tests or deciding if a change needs a device."
---

# NSH testing

NSH runs your real reactive graph, layout, and virtualization headlessly at 60 Hz with no window. Pair this skill with `test-quality-*` for general test design.

## Verification Levels

| Level | Command | Proves | Misses |
|---|---|---|---|
| Type check / Build | `nsh check` / `nsh build` | TS types / unknown classes, capability typos | Runtime behavior |
| Headless TSX / Rust | `nsh test` / `cargo test` | Logic, state, capabilities, `back`, dialogs | Pixels, device text metrics, image `onLoad` |
| Real platform | `nsh test --target <t>` | Real input, native dialogs, `screenshot()` | Other platforms |
| Native E2E | XCUITest, Espresso, Maestro | OS integration via `testID` | Speed |

Run both `nsh check` and `nsh build` (neither implies the other), and never treat a headless pass as visual proof.

## Writing Headless Tests

```tsx
// App.test.tsx
const app = await open("./App.tsx", {
  clock: { time: new Date("2026-01-01T09:00:00Z") },
  storage: { draft: "Buy milk" },
  network: {
    "GET <api-endpoint>": { body: [{ id: 1, title: "Walk the dog" }] },
    "POST <api-endpoint>": (req) => ({ status: 201, body: { id: 2, ...JSON.parse(req.body!) } }),
  },
});
await app.waitFor("text:Walk the dog");
await app.press("role:button[Add]");
await app.clock!.runFor(10_000);
expect(app.storage().draft).toBe("Call Sam");
```

- **Selectors:** Prefer `role:button[Save]` or `label:Close`, then `text:Saved` or `id:new-todo` (`testID`). Chain with `>>` (`id:cart >> role:button[Remove]`), use `nth=` only as last resort. Regexes (`text:/^Buy/i`) use Rust `regex` (no look-around). Text starting with `word:` needs `text:` prefix. Actions require **exactly one** match; queries see only the top stack page and top modal.
- **Error codes:** Assert `code` (`ERR_NSH_TEST_NOT_FOUND`, `ERR_NSH_TEST_DISABLED`, `ETIMEDOUT`, `ERR_NSH_TEST_NO_BACK`, `ERR_NSH_TEST_UNSUPPORTED`), not message strings.
- **Waiting & clocks:** Steps settle after 100 ms idle + finite animations. Use `waitFor(sel, { state: "gone" })` or `waitUntil(fn)`, never `app.wait()` for races. Pass `clock: {}` for timers/animations (`runFor(ms)` steps timers in order; `fastForward(ms)` jumps; `setSystemTime(t)` sets wall time).
- **Network & capabilities:** Unmatched requests fail; bare URL = `GET`, `*` = wildcard, `network: "live"` for real sockets (`net.connect` / `websocket` otherwise reject with `ERR_NSH_TEST_NETWORK`). Tests enforce `nsh.json` `capabilities` (`ERR_ACCESS_DENIED`).
- **Host simulation:** `open("./App.tsx", { host: { params, handlers } })` (annotate handler params to satisfy `nsh check`):

```tsx
const app = await open("./App.tsx", {
  host: {
    params: { conversation: "c-42" },
    handlers: { "user.profile": async ({ id }: { id: number }) => ({ id, name: "Ada" }), analytics: null },
  },
});
await app.press("Profile");
expect(app.host.calls()).toEqual([{ name: "user.profile", data: { id: 7 } }]);
await app.host.send("conversation.open", { id: "c-43" });
```

- **Quick probe:** `echo 'await app.press("Add")' | nsh test App.tsx` runs a one-off step against live network for fast debugging.

## Rust Tests & Real Platforms

Match your crate's NSH version in `[dev-dependencies]` (`nsh-engine`, `nsh-testing`). Always `wait_for` initial UI before acting after `Headless::start`:

```rust
// tests/app.rs
let mut app = Headless::start(EngineConfig::new(Root::of::<nsh_app_my_app::App>())).unwrap();
app.wait_for("text:Add").unwrap();
app.type_text("id:new-todo", "Buy milk").unwrap();
app.press("text:Add").unwrap();
app.wait_for("text:Buy milk").unwrap();
```

`EngineConfig` mirrors `open`: `MemoryStorage::new(entries)`, `StubNetwork`, `viewport`, `environment`, `Clock::manual(time)`. Running `nsh test` in a Rust project runs `cargo test` then `*.test.tsx`.

- **Real targets (`--target`):** `macos`, `linux` (`xvfb-run -a` if headless), `windows`, `gpui`, `web` (Chrome/Edge or `--browser <PATH>`), `ios`, `android`. On macOS use `--display 1` for main display. `app.screenshot(path)` only works with `--target`. `width`, `height`, and `host.handlers` fail on mobile targets with `ERR_NSH_TEST_UNSUPPORTED`—split platform-only tests into separate files.
- **Exclude device-only tests from headless discovery:** Keep the `*.test.tsx` or `*.test.ts` suffix. Put device-only tests in a hidden directory such as `tests/.device/`, which root-level discovery skips. Run them by explicit path with `nsh test tests/.device/Look.test.tsx --target macos` (substitute your target). A normal subdirectory is still discovered, and an arbitrary suffix such as `*.device.tsx` can make NSH treat the file as an app entry.
- **CI:** Run `nsh check`, `nsh build App.tsx` (grep for `warn` if strict), and `nsh test --junit test-results.xml` from the app root. Run device-only tests in a separate target job. Break code on purpose to verify every new test can fail.

## What Headless Proves vs Misses

| Headless proves | Headless does NOT prove |
|---|---|
| Animations run to end state (`clock: {}`) | Visual look, colors, or unstyled invisible parts |
| `back` pops / triggers `popOnBack`, `onDialog`, `onPick` | Native system headers, swipe gestures, OS pickers |
| `capabilities` enforcement, clipboard text, opened URLs | Device OS permissions, image `onLoad`/`onError` |
| Approximate layout & virtualization recycling | Exact device text sizes or real keyboard avoidance |

## Review Checklist

- [ ] Each test opens an isolated app with `role`/`label`/`id` selectors (no `nth=` unless unavoidable).
- [ ] Network is stubbed; timers and animations use `clock: {}`; no `app.wait()` for races.
- [ ] Error paths (offline, `ERR_ACCESS_DENIED`, `ERR_NSH_TEST_DISABLED`) are asserted by `code`.
- [ ] New tests were seen to fail by breaking app code; visible UI was checked on a real `--target`.
