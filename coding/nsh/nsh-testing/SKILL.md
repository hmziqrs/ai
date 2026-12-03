---
name: nsh-testing
description: "Write fast, deterministic NSH tests with nsh test and nsh_testing: selectors, network and storage stubs, manual clocks, host simulation, real-platform targets, and CI. Use when adding or fixing NSH tests or deciding if a change needs a device."
---

# NSH testing

NSH runs your real reactive graph, layout, and virtualization headlessly at 60 Hz with no window. Pair this skill with `test-quality-*` for general test design.

## Verification Levels

| Level | Command | Proves | Misses |
|---|---|---|---|
| Type check | `nsh check` | TS prop types and imports | Bundling and build-time validation |
| App build | `nsh build App.tsx` | Bundle generation, known classes and manifest capability keys | Runtime behavior and TS type checking |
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

For a request-driven transition, hold the response until the test has checked the pending state. This fixture's app retains its draft through failure and removes it after a successful save.

```tsx
import { expect, open, test, type StubResponse } from "nsh/test";

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((finish) => { resolve = finish; });
  return { promise, resolve };
}

test("retains the draft until retry succeeds", async () => {
  const requests = [deferred<(response: StubResponse) => void>(), deferred<(response: StubResponse) => void>()];
  const requestBodies: (string | null | undefined)[] = [];
  const app = await open("./App.tsx", {
    clock: {},
    storage: { draft: "Buy milk" },
    network: {
      "POST https://api.example.test/notes": (request) => {
        requestBodies.push(request.body);
        const pending = requests[requestBodies.length - 1];
        return pending
          ? new Promise<StubResponse>((respond) => pending.resolve(respond))
          : { status: 500 };
      },
    },
  });
  await app.waitFor("role:button[Save]");
  expect(app.storage()).toEqual({ draft: "Buy milk" });
  expect(requestBodies).toHaveLength(0);

  const saving = app.press("role:button[Save]");
  const respondToSave = await requests[0].promise;
  expect(app.enabled("role:button[Save]")).toBe(false);
  expect(app.storage()).toEqual({ draft: "Buy milk" });
  respondToSave({ status: 503 });
  await saving;
  await app.waitFor("role:button[Retry]");
  expect(app.shows("text:Could not save")).toBe(true);
  expect(app.storage()).toEqual({ draft: "Buy milk" });

  const retrying = app.press("role:button[Retry]");
  const respondToRetry = await requests[1].promise;
  expect(app.storage()).toEqual({ draft: "Buy milk" });
  expect(requestBodies.map((body) => JSON.parse(body ?? "null"))).toEqual([
    { text: "Buy milk" }, { text: "Buy milk" },
  ]);
  respondToRetry({ status: 201, body: { id: 1 } });
  await retrying;
  await app.waitFor("text:Saved");
  expect(app.shows("role:button[Retry]")).toBe(false);
  expect(app.storage()).toEqual({});
  expect(requestBodies).toHaveLength(2);
});
```

NSH waits for the app to settle before a press resolves. Start the press, await the stub's arrival, inspect pending state, then release the stub and await the press. Use a separate offline case with `app.setNetworkState({ kind: "none" })` and a failing response stub if the app still makes a request. Use separate manifest and host fixtures for capability denial.

- **Selectors:** Prefer `role:button[Save]` or `label:Close`, then `text:Saved` or `id:new-todo` (`testID`). Chain with `>>` (`id:cart >> role:button[Remove]`), use `nth=` only as last resort. Regexes (`text:/^Buy/i`) use Rust `regex` (no look-around). Text starting with `word:` needs `text:` prefix. Actions require **exactly one** match; queries see only the top stack page and top modal.
- **Error codes:** Assert `code` (`ERR_NSH_TEST_NOT_FOUND`, `ERR_NSH_TEST_DISABLED`, `ETIMEDOUT`, `ERR_NSH_TEST_NO_BACK`, `ERR_NSH_TEST_UNSUPPORTED`), not message strings.
- **Waiting & clocks:** Steps settle after 100 ms idle + finite animations. Use `waitFor(sel, { state: "gone" })` or `waitUntil(fn)` for observable state. Pass `clock: {}` for timers and animations. Drive deadlines explicitly with `runFor(ms)` (steps timers in order), `fastForward(ms)` (jumps), or `setSystemTime(t)` (sets wall time). Resolve stubbed responses directly for request ordering.
- **Network & capabilities:** Unmatched requests fail; bare URL = `GET`, `*` = wildcard, `network: "live"` for real sockets (`net.connect` / `websocket` otherwise reject with `ERR_NSH_TEST_NETWORK`). Tests enforce `nsh.json` `capabilities` (`ERR_ACCESS_DENIED`).
- **Host simulation:** pass `host: { params, handlers }` to `open()` so the bridge exists before the app mounts (annotate handler params to satisfy `nsh check`). Use separate fixture roots with explicit `nsh.json` host allowances for allowed and denied cases. A missing handler tests handler lookup. To prove denial, register the handler in the denied fixture too, then assert `ERR_ACCESS_DENIED` and that the handler saw no call. Keep setup per test and clean any shared state in `afterEach`; the runner owns the app instances.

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
- **CI:** Run `nsh check`, `nsh build App.tsx`, and a headless test job from the app root. Use separate jobs and fresh reports for required device cases. Run the following in an Android job, adjusting the case and path. The [JUnit gate](scripts/require-junit-passes.py) verifies exact passing cases and exits nonzero for missing reports, duplicate cases, skipped cases, failures, and errors. Make the behavior wrong once to prove the new test can fail.

```bash
set -eu
report_dir=$(mktemp -d)
gate="${NSH_TESTING_SKILL_DIR:-.agents/skills/nsh-testing}/scripts/require-junit-passes.py"
nsh test tests/.device/Editor.test.tsx --target android --junit "$report_dir/android.xml"
python3 "$gate" \
  "$report_dir/android.xml" 'Editor.test.tsx::keeps Save reachable above the IME'
```

The command defaults to a project-installed skill directory. Set `NSH_TESTING_SKILL_DIR` for other installations. Match `classname::name` from the generated XML, or pass just the name when it is unique across the report. Pass each required test as a separate argument. Preserve the runner's exit status and retain the XML as a job artifact when diagnosing a failure.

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
