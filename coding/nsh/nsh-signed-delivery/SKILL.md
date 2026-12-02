---
name: nsh-signed-delivery
description: "Ship signed NSH packages (.nshpkg) to embedded hosts: root/release keys, nsh publish/verify/revoke, rollback protection, capability declarations, host grants, VM limits, and compatibility. Use when delivering OTA TSX screens or third-party mini apps."
---

# NSH signed delivery

Signed packages (`.nshpkg`) deliver TSX screens or third-party mini apps to embedded hosts after release. (`nsh publish` refuses Rust `"root"` apps.) NSH verifies and runs packages; downloading and storage are the host's responsibility. QuickJS does not validate bytecode, so bytecode only loads from app resources, dev servers, or verified `.nshpkg` files.

## Trust Model & Keys

- `root.secret` stays offline (never in CI, `*.secret` git-ignored); `root.pub` ships inside the host app.
- `release.secret` + `release.cert` sign packages in CI; leaked release keys are revoked without an app update.

```bash
nsh keygen keys/root && nsh keygen keys/release
nsh certify --root keys/root.secret --key keys/release.pub --apps 'dev.example.*' --days 90 -o keys/release.cert
```

Use the narrowest `--apps` pattern and <=365 days. Set a real app `id` in `nsh.json` (placeholder `com.example.*` warns).

## Publish, Verify & Revoke

Raise `build` in `nsh.json` on every release. Always pass `--root` to `nsh verify`:

```bash
nsh publish App.tsx --key keys/release.secret --cert keys/release.cert
nsh verify .nsh/out/com.example.quotes-2.nshpkg --root keys/root.pub
```

- **Publish flags:** `--min-runtime <ver>` (or `minRuntime` in `nsh.json`; defaults to CLI version), `--source-map file|none` (default `package` embeds original source!), `--strip-debug` (removes stack positions). Re-signing (`nsh publish ci.nshpkg ...`) produces a new SHA-256.
- **Verification order on device:** cert chains to trusted root -> release key not revoked -> package signature -> cert covers app id & signing time -> min runtime -> file hashes -> package not revoked -> `build` >= highest accepted. Refused packages leave the running app intact.
- **Revoking:** Always `--extend` the last list with a higher `--sequence` (old lists cannot replay). If a release key leaks: revoke key, `keygen` + `certify` replacement, raise `build`, publish replacement before shipping the revocation list.

```bash
nsh revoke --root keys/root.secret --extend revocations.json --key a8c8b08365db0600 -o revocations-2.json
```

## Loading in the Host

Verify off the UI thread; load on it. Set limits and grants before loading.

```swift
// iOS (Delivery.swift)
let trust = try NshTrust(stateDirectory: support.appendingPathComponent("nsh"))
try trust.addRoot(rootPublicKey)
if let revocations { try trust.updateRevocations(revocations) }
app.limits = NshLimits(memoryMB: 128, callBudget: 1, maxNodes: 50_000)
try app.grantCapabilities(#"{ "network": { "hosts": ["<api-host>"] } }"#)
let info = try await app.loadPackage(at: downloaded, trust: trust)
```

```java
// Android (Delivery.java — call Trust/openPackage off UI thread, runPackage on UI thread)
NshTrust trust = new NshTrust(new File(activity.getFilesDir(), "nsh"));
if (!trust.addRoot(rootPublicKey)) throw new IllegalStateException("invalid root key");
if (revocations != null && !trust.updateRevocations(revocations)) Log.w("nsh", "revocation not applied");
NshPackage pkg = trust.openPackage(downloaded); // throws RefusedException; running app stays intact
activity.runOnUiThread(() -> {
    nsh.setLimits(128, 0, 0, 1000, 50_000);
    nsh.setGrantedCapabilities("{ \"network\": { \"hosts\": [\"<api-host>\"] } }");
    nsh.runPackage(pkg);
});
```

- **Acceptance catch:** iOS/Android `openPackage` records the new `build` immediately (no rollback). GPUI can verify first and accept after first frame.

## Capabilities, Limits & Hardening

Requests must pass **both** `nsh.json` `"capabilities"` and host grants. Known top-level keys: `network`, `webview`, `statusBar`, `clipboard`, `picker`, `speech`, `openUrl`, `process`, `fs`, `host`.

```json
"capabilities": {
  "network": { "hosts": ["*.cdn.<host>"], "http": [{ "host": "<api-host>", "methods": ["GET"], "pathPrefix": "/v1/" }] },
  "clipboard": true, "host": ["user.*"], "openUrl": { "schemes": ["https", "mailto"] }
}
```
- **Omitted `"capabilities"`** allows everything except `network.sockets`, `host`, and `webview.input`. Always declare and review third-party manifests.
- **Wildcards:** `*.<domain>` does not match `<domain>`—list both. `webview.hosts` checks top-level navigation only.
- **Typos:** `nsh check` ignores capability typos; `nsh build` catches unknown keys. Refusals reject with `ERR_ACCESS_DENIED` (`permission`, `resource`).
- **Native components & Rust:** Capabilities do not restrict registered native components or a Rust crate's own native code.
- **VM limits (defaults):** 256 MB heap, 4096 KB stack (`RangeError`), 10 s bundle eval, 2 s per-call budget, 200k nodes, 8M queued ops, 1M canvas ops. Test tight limits via `nsh run App.tsx --limits memory=128MB,call=500ms`.
- **Hardening:** `nsh test` and `nsh publish` freeze shared prototypes and remove `eval`/`Function`; `nsh run` (even `--release`) is **not** hardened.

## Compatibility & Review Checklist

Packages built for an older runtime run on newer hosts. Unknown capabilities in a newer package are ignored (never widened); for host grants, do not assume uniform whole-grant fallback across runtime versions—validate and reject unknown keys explicitly (e.g., check `grantCapabilities` / `setGrantedCapabilities`). Include `default` in `switch` on `platform.os` or states, and test against `--min-runtime`.

- [ ] `root.secret` is offline; `*.secret` is git-ignored; `root.pub` is bundled in the host.
- [ ] Certificates use narrow `--apps` patterns and <=365 days; every release raises `build` and runs `nsh verify --root`.
- [ ] Revocation lists `--extend` the previous list and are fetched/applied before `openPackage`.
- [ ] Third-party manifests declare capabilities (reviewed), host sets grants + limits before load, and no sensitive native components are registered.
- [ ] Releases are tested with `nsh test` or packaged builds (hardened), not just `nsh run`.
