---
name: nsh-host-embedding
description: "Embed NSH apps inside iOS, Android, macOS, Windows, Linux, GPUI, or web hosts: platform views, bundles, configure-then-load order, host.call/host.on channel, native components, and theme overrides. Use when integrating an NSH screen into a native app."
---

# NSH host embedding

Each NSH host view runs an isolated engine (its own thread, VM, limits, and capabilities) with no global singletons, so one native app can host multiple NSH views simultaneously.

## Platform Views & Bundles

| Host | View / Entry | Artifact / Crate | Runs |
|---|---|---|---|
| iOS (Swift) | `NshAppView` (`UIView`, `@MainActor`) | `NativeShell.xcframework` | Bundles, signed packages |
| Android | `NshView` (`FrameLayout`) | `nsh.aar` | Bundles, signed packages |
| macOS / Win / Linux / iOS (Rust) | `AppView` | `nsh-platform-{macos,windows,linux,ios}` | Rust root, bundles |
| GPUI | `AppView` (`Entity`) | `nsh-platform-gpui` | Rust root, bundles, signed packages |
| Web | `createPlayer` (`nsh.js`) / `iframe` | `nsh package --target web` | TSX modules / Rust via iframe |

Homebrew ships mobile frameworks at `$(brew --prefix nsh)/libexec/embed/{ios,android}/`. Link `NativeShellDev.xcframework` / `nsh-dev.aar` in Debug only, and `NativeShell` / `nsh` in Release. Read the pinned AAR manifest for the deployment floor (the 0.8.0 AAR declares API 28).

Check the versions of both the framework linked into the host and the CLI that builds the package. When the framework comes from Homebrew, check `brew list --versions nsh` separately from `nsh --version`. Pin a matching SDK and CLI for release fixtures and test a signed package with the default minimum runtime. [Versioned NSH distributions](https://nsh.dev/docs/installation/#installing-a-release)

For a manual `swiftc` link against the 0.8.0 static iOS SDK, add `-framework Network` if the linker reports unresolved `_nw_path_*` symbols.

Build release assets with `nsh build App.tsx --release --out MyApp/nsh` (`bundle.nshc`, `bundle.js`, `bundle.js.map`, `capabilities.json`, `app.json`, `assets/`). Add `nsh` as a folder reference on iOS or under `assets/nsh` on Android. **Security:** QuickJS does not validate bytecode—load `.nshc` only from app resources, dev servers, or verified `.nshpkg` packages, never raw storage.

## Setup Order & Platform Config

Configure settings before loading (post-load changes wait for the next load; locale, font scale, and `setThemeOverrides` apply immediately):
1. Register native components (`register(component:)`).
2. Set limits (`NshLimits` / `setLimits` — note Swift `NshLimits(callBudget:)` is in **seconds**, whereas Android `setLimits(..., callMs, ...)` is in **milliseconds**, `1` s == `1000` ms), capability grants (`grantCapabilities` / `setGrantedCapabilities`), storage/cache dirs.
3. Set launch `params`.
4. Add host handlers (`handle(...)`).
5. Load bundle or package (`loadBundle` / `loadAssetBundle`; for `.nshpkg`, iOS verifies via `loadPackage(at:trust:)`, whereas Android verifies via `NshTrust.openPackage` off the UI thread before `runPackage`).

```swift
// iOS (EmbedController.swift)
app.onError = { msg in print("nsh error: \(msg)") }
app.register(component: "embed.badge") { ctx in Badge(ctx) }
app.limits = NshLimits(memoryMB: 128, callBudget: 1, maxNodes: 50_000)
app.params = ["conversation": "c-42", "badgeAvailable": true]
app.handle("user.profile") { data, reply in
    guard let id = (data as? [String: Any])?["id"] as? String, !id.isEmpty else {
        reply.reject("invalid profile id")
        return
    }
    reply.resolve(["id": id, "name": "Ada"])
}
try app.grantCapabilities(#"{ "host": ["user.profile"] }"#)
guard let url = Bundle.main.url(forResource: "bundle", withExtension: "nshc", subdirectory: "nsh") else {
    throw CocoaError(.fileNoSuchFile)
}
try app.loadBundle(at: url)
```

```java
// Android (MainActivity.java)
nsh = new NshView(this);
nsh.setErrorListener(msg -> Log.e("nsh", msg));
nsh.registerComponent("embed.badge", Badge::new);
nsh.setLimits(128, 0, 0, 1000, 50_000); // memoryMB, stackKB, loadMs, callMs, nodes
Map<String, Object> params = new HashMap<>();
params.put("conversation", "c-42");
params.put("badgeAvailable", true);
if (!nsh.setParams(params)) throw new IllegalStateException("invalid launch params");
nsh.handle("user.profile", (data, reply) -> {
    Object value = data instanceof Map ? ((Map<?, ?>) data).get("id") : null;
    if (!(value instanceof String) || ((String) value).isEmpty()) {
        reply.reject("invalid profile id");
        return;
    }
    Map<String, Object> profile = new HashMap<>();
    profile.put("id", value);
    profile.put("name", "Ada");
    reply.resolve(profile);
});
if (!nsh.setGrantedCapabilities("{ \"host\": [\"user.profile\"] }")) {
    throw new IllegalStateException("invalid capability grant");
}
if (!nsh.loadAssetBundle("nsh")) {
    throw new IllegalStateException("bundled NSH screen unavailable");
}
```

- **iOS:** Min iOS 15.0. Static framework = **Do Not Embed** (`--dynamic` = **Embed & Sign**). Set `CADisableMinimumFrameDurationOnPhone = YES` in `Info.plist` for 120 Hz. Forward `preferredStatusBarStyle`, `prefersStatusBarHidden`, `preferredStatusBarUpdateAnimation` from `NshAppView`. Debug dev server: `app.connectDevServer(URL(string: "ws://127.0.0.1:8790/ws")!)`.
- **Android:** `setGrantedCapabilities` returns `false` on invalid JSON—check it. Call `nsh.destroy()` in `onDestroy()`. Set `android:enableOnBackInvokedCallback="true"` for predictive back, leave `windowSoftInputMode` unset or `adjustResize`, and declare `android:configChanges` to survive rotation.
- **Rust hosts:** Call `set_ui_sets(vec![nsh_base::registry(), crate::registry()])` before creating the first `AppView`. On macOS, create the view on the main thread and register host-native factories with `AppView::register_component` before `load`. The crate UI sets and the per-view native factories are separate. [NSH macOS host documentation](https://nsh.dev/docs/macos/)
- **Web:** `createPlayer(el, { wasm, assetBase, host: { call } })` + `player.runModule(...)` + `player.hostEvent(name, data)`. Or set `web.host` in `nsh.json` to a module exporting `createHost(player)` (testable headlessly via `--web-host <module>`).
- **Download support is backend-specific:** The documented signed-package loaders are Swift iOS `loadPackage(at:trust:)`, Android `NshTrust.openPackage` plus UI-thread `runPackage`, and GPUI `verify_package` plus `run_package` and `accept_package`. A macOS AppKit `AppView` starts with app-owned Rust/TSX bundles. For downloaded packages on macOS, use a supported package backend such as GPUI, or keep that feature disabled on AppKit until the pinned host exposes a documented loader. Never pass an unverified download to a bundled-code path. See [platform support](https://nsh.dev/docs/platforms/) and [signed packages](https://nsh.dev/docs/signed-packages/).

## Host Channel & Native Components

TSX reads `host.params`, calls `await host.call(name, data, { timeout })` (default 30s), fires `host.post(name, data)`, and subscribes via `host.on(name, cb)` (early host `send()` events are queued until listened). Check `host.available()` for standalone fallbacks.

Both `nsh.json` (`"capabilities": { "host": ["user.*", "analytics"] }`) and host grants must allow a call. Use trailing dot on prefixes (`"user.*"`, not `"user*"`). Names: 1–128 chars (`[A-Za-z0-9_.:-]`, no `..`).

| Error code | Cause |
|---|---|
| `ERR_ACCESS_DENIED` | Missing from `capabilities.host` or host grant |
| `ERR_NSH_HOST_ERROR` | No handler registered, handler threw, or reply released unanswered |
| `ERR_FEATURE_UNAVAILABLE_ON_PLATFORM` | No host embeds the app (or `host.handlers: {}` in test) |
| `ETIMEDOUT` | Handler exceeded timeout |

**Native components:** Declare in TSX with `nativeComponent<{ text?: string }, { tap: { count: number } }>("embed.badge", { props: ["text"], events: ["tap"] })` (Rust: `native("embed.badge")`). Use the same name, field types and event payloads on each supported host.
- Prefix with company/app (`nsh/` is reserved). Register identical names/props on each supported host before load. Run the same registration path in Debug and Release. Missing names render empty views, so assert that the real component is present in a packaged release.
- Leaf nodes only (no children); JSON props only (removed props arrive as `nil`/`null`). Report intrinsic size via `context.setSize(...)`.
- Validate props, command arguments, and bridge calls at the native boundary. For example, Android `setProp("text", value)` can set the label to `value instanceof String ? (String) value : ""`, clearing a recycled label on removal or invalid input. Use `value as? String ?? ""` on Swift or `value.and_then(JsonValue::as_str).unwrap_or_default()` on Rust, and apply any product-specific size bounds before rendering. Never coerce arrays or maps to label text. A malformed bridge call can reach its handler; a denied call must stop before the handler.
- Gate each optional component via a host-provided availability flag set after the factory is registered. With no flag, render normal TSX fallback content. An empty native view when the flag is true is a packaging failure. Do not treat `host.available()` as proof that a named component is registered.
- Signing establishes code provenance and the manifest plus the host grant governs capability requests. Native components sit outside those grants. Keep sensitive factories, handlers, params and state in the app-owned view. Use a separate view and safe per-view factory set for downloaded content, including reviewing any shared Rust UI sets.

**Theme overrides:** `app.setThemeOverrides(json)` uses `nsh.json` `"theme"` format, overrides matching tokens immediately, and requires tokens to also exist in the app's `theme.json` so `nsh build` recognizes them.

## Testing & Review Checklist

Test the TSX side headlessly with `open("./App.tsx", { host: { params, handlers } })`, asserting `app.host.calls()`, `app.host.posts()`, and `app.host.send(...)`. `host.handlers` is headless-only (`--target` rejects with `ERR_NSH_TEST_UNSUPPORTED`); always verify real host integration on a device/simulator.

| Layer | Expected outcomes |
|---|---|
| Type and host boundary | Check the TSX wrapper with `nsh check`, compile native adapters, and table-test valid text, removal/null, arrays/maps, and invalid commands. Test standalone mode with no availability flag. |
| Headless bridge | Allow a fixture call and assert the request and reply. Register its handler in a denied fixture too, and assert `ERR_ACCESS_DENIED` with no handler observation. Separately assert malformed data is rejected by the registered handler. |
| Packaged host | Run the same registration smoke in Debug and the signed optimized Release host. Assert real native pixels or accessibility and an event from the component, then exercise missing registration, malformed payload, denied call and untrusted package on the appropriate native target. Compile success alone cannot prove factory registration or first-frame rendering. |

- [ ] Configure components, limits, grants, params, and handlers before loading.
- [ ] `onError` / error listener wired to host logging; Release builds never link Dev frameworks.
- [ ] Bytecode loads only from app bundle, dev server, or verified `.nshpkg` (never raw storage).
- [ ] Standalone builds handle `host.available() === false`; web provides native-component fallbacks.
- [ ] Identical native component names and props registered on iOS and Android.
