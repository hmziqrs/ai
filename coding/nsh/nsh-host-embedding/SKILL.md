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
| Android | `NshView` (`FrameLayout`, API 28+) | `nsh.aar` | Bundles, signed packages |
| macOS / Win / Linux / iOS (Rust) | `AppView` | `nsh-platform-{macos,windows,linux,ios}` | Rust root, bundles |
| GPUI | `AppView` (`Entity`) | `nsh-platform-gpui` | Rust root, bundles |
| Web | `createPlayer` (`nsh.js`) / `iframe` | `nsh package --target web` | TSX modules / Rust via iframe |

Homebrew ships mobile frameworks at `$(brew --prefix nsh)/libexec/embed/{ios,android}/`. Link `NativeShellDev.xcframework` / `nsh-dev.aar` in Debug only, and `NativeShell` / `nsh` in Release.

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
app.params = ["conversation": "c-42"]
app.handle("user.profile") { data in ["id": (data as? [String: Any])?["id"] ?? 0, "name": "Ada"] }
app.handle("analytics") { data, _ in print("analytics", data ?? "") }
try app.grantCapabilities(#"{ "network": { "hosts": ["<api-host>"] }, "host": ["user.*", "analytics"] }"#)
if let url = Bundle.main.url(forResource: "bundle", withExtension: "nshc", subdirectory: "nsh") { try app.loadBundle(at: url) }
```

```java
// Android (MainActivity.java)
nsh = new NshView(this);
nsh.setErrorListener(msg -> Log.e("nsh", msg));
nsh.setLimits(128, 0, 0, 1000, 50_000); // memoryMB, stackKB, loadMs, callMs, nodes
nsh.setParams(Map.of("conversation", "c-42"));
nsh.handle("user.profile", (data, reply) -> reply.resolve(Map.of("id", ((Map<?, ?>) data).get("id"), "name", "Ada")));
if (!nsh.setGrantedCapabilities("{ \"network\": { \"hosts\": [\"<api-host>\"] }, \"host\": [\"user.*\"] }")) {
    throw new IllegalStateException("invalid capability grant");
}
nsh.loadAssetBundle("nsh"); // assets/nsh/bundle.nshc; call nsh.destroy() in onDestroy()
```

- **iOS:** Min iOS 15.0. Static framework = **Do Not Embed** (`--dynamic` = **Embed & Sign**). Set `CADisableMinimumFrameDurationOnPhone = YES` in `Info.plist` for 120 Hz. Forward `preferredStatusBarStyle`, `prefersStatusBarHidden`, `preferredStatusBarUpdateAnimation` from `NshAppView`. Debug dev server: `app.connectDevServer(URL(string: "ws://127.0.0.1:8790/ws")!)`.
- **Android:** `setGrantedCapabilities` returns `false` on invalid JSON—check it. Call `nsh.destroy()` in `onDestroy()`. Set `android:enableOnBackInvokedCallback="true"` for predictive back, leave `windowSoftInputMode` unset or `adjustResize`, and declare `android:configChanges` to survive rotation.
- **Rust hosts:** Call `set_ui_sets(vec![nsh_base::registry(), crate::registry()])` once before creating `AppView`, then `view.load(Root::of::<crate::App>().into())`.
- **Web:** `createPlayer(el, { wasm, assetBase, host: { call } })` + `player.runModule(...)` + `player.hostEvent(name, data)`. Or set `web.host` in `nsh.json` to a module exporting `createHost(player)` (testable headlessly via `--web-host <module>`).

## Host Channel & Native Components

TSX reads `host.params`, calls `await host.call(name, data, { timeout })` (default 30s), fires `host.post(name, data)`, and subscribes via `host.on(name, cb)` (early host `send()` events are queued until listened). Check `host.available()` for standalone fallbacks.

Both `nsh.json` (`"capabilities": { "host": ["user.*", "analytics"] }`) and host grants must allow a call. Use trailing dot on prefixes (`"user.*"`, not `"user*"`). Names: 1–128 chars (`[A-Za-z0-9_.:-]`, no `..`).

| Error code | Cause |
|---|---|
| `ERR_ACCESS_DENIED` | Missing from `capabilities.host` or host grant |
| `ERR_NSH_HOST_ERROR` | No handler registered, handler threw, or reply released unanswered |
| `ERR_FEATURE_UNAVAILABLE_ON_PLATFORM` | No host embeds the app (or `host.handlers: {}` in test) |
| `ETIMEDOUT` | Handler exceeded timeout |

**Native components:** Declare in TSX with `nativeComponent<Props, Events>("acme.badge", { props: ["text"], events: ["tap"] })` (Rust: `native("acme.badge")`).
- Prefix with company/app (`nsh/` is reserved). Register identical names/props on iOS and Android before load; missing names render empty views.
- Leaf nodes only (no children); JSON props only (removed props arrive as `nil`/`null`). Report intrinsic size via `context.setSize(...)`.
- **Capabilities do not apply** to native components—never expose sensitive host views to untrusted bundles. Provide a web fallback.

**Theme overrides:** `app.setThemeOverrides(json)` uses `nsh.json` `"theme"` format, overrides matching tokens immediately, and requires tokens to also exist in the app's `theme.json` so `nsh build` recognizes them.

## Testing & Review Checklist

Test the TSX side headlessly with `open("./App.tsx", { host: { params, handlers } })`, asserting `app.host.calls()`, `app.host.posts()`, and `app.host.send(...)`. `host.handlers` is headless-only (`--target` rejects with `ERR_NSH_TEST_UNSUPPORTED`); always verify real host integration on a device/simulator.

- [ ] Configure components, limits, grants, params, and handlers before loading.
- [ ] `onError` / error listener wired to host logging; Release builds never link Dev frameworks.
- [ ] Bytecode loads only from app bundle, dev server, or verified `.nshpkg` (never raw storage).
- [ ] Standalone builds handle `host.available() === false`; web provides native-component fallbacks.
- [ ] Identical native component names and props registered on iOS and Android.
