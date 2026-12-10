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
nsh verify .nsh/out/dev.example.quotes-2.nshpkg --root keys/root.pub
```

- **Publish flags:** `--min-runtime <ver>` (or `minRuntime` in `nsh.json`; defaults to CLI version), `--source-map file|none` (default `package` embeds original source!), `--strip-debug` (removes stack positions). Re-signing (`nsh publish ci.nshpkg ...`) produces a new SHA-256.
- **Signature, acceptance, health:** First authenticate the certificate against a trusted root, verify its app ID and signing-time scope, and check the package signature, runtime compatibility, file hashes, and active revocations. Next enforce the persisted `build` high-water mark for this app ID. Finally observe startup and first-frame health in the host. A signed package can meet the trust checks and still crash at startup. Cryptographic refusal leaves the running app intact.
- **Revoking:** Always `--extend` the last list with a higher `--sequence` (old lists cannot replay). If a release key leaks: revoke key, `keygen` + `certify` replacement, raise `build`, publish replacement before shipping the revocation list.
- **Freshness and offline use:** Keep the applied revocation state across restarts. Confirm the expected list applied before accepting a new download, including CDN-cached downloads. An idempotent repeat requires evidence that the exact authenticated list is already applied. If freshness cannot be confirmed, deny new activations. Cached content may continue only while allowed by an explicit freshness window and local revocation state. Reject known-revoked or stale packages and use trusted bundled content when no cached package qualifies. A package signature does not establish revocation freshness.

```bash
nsh revoke --root keys/root.secret --extend revocations.json --key a8c8b08365db0600 -o revocations-2.json
```

## Loading in the Host

Verify off the UI thread and dispatch activation on it. Set limits and validate grants before the acceptance call. Serialize update attempts for each app ID so the checked trust policy, host grants, package handle, and health result belong to the same attempt.

```swift
// iOS (Delivery.swift)
let trust = try NshTrust(stateDirectory: support.appendingPathComponent("nsh"))
try trust.addRoot(rootPublicKey)
if let revocations { try trust.updateRevocations(revocations) }
app.limits = NshLimits(memoryMB: 128, callBudget: 1, maxNodes: 50_000)
try app.grantCapabilities(#"{ "network": { "hosts": ["api.example.test"] } }"#)
let info = try await app.loadPackage(at: downloaded, trust: trust)
```

```java
// Android (Delivery.java) — UI thread before scheduling the update.
nsh.setLimits(128, 0, 0, 1000, 50_000);
if (!nsh.setGrantedCapabilities("{ \"network\": { \"hosts\": [\"api.example.test\"] } }")) {
    throw new IllegalStateException("invalid host capability policy");
}

// Background task scheduled after the UI setup above.
try (NshTrust trust = new NshTrust(new File(activity.getFilesDir(), "nsh"))) {
    if (!trust.addRoot(rootPublicKey)) throw new IllegalStateException("invalid root key");
    // The caller checks offline freshness for any cached list already applied.
    if (newRevocations != null && !trust.updateRevocations(newRevocations)) {
        throw new IllegalStateException("new revocation list was not applied");
    }
    NshPackage pkg = trust.openPackage(downloaded);
    activity.runOnUiThread(() -> {
        try (NshPackage packageToRun = pkg) {
            if (!activity.isDestroyed()) nsh.runPackage(packageToRun);
        }
    });
}
```

- **iOS and Android:** Swift `loadPackage` and Android `openPackage` verify and record the accepted `build` before health can be known. In Swift, set `NshAppView.onError` before loading and require a visible frame or explicit readiness signal before declaring startup healthy. `loadPackage` can return package info while the runtime reports a startup error through `onError`. A failed first frame cannot make a lower build eligible. Forward-repair by publishing known-good code as a higher build signed by a currently authorized key. Use a trusted bundled fallback if the host supports it and preserve the trust state across failure and restart.
- **GPUI:** Use `verify_package` then `run_package` and observe the first frame or another explicit health signal before `accept_package`. If health fails, keep the previous eligible content and do not accept the failed candidate. Sustain the same monotonic high-water policy for later activations.

## Capabilities, Limits & Hardening

Requests must pass **both** `nsh.json` `"capabilities"` and host grants. Known top-level keys: `network`, `webview`, `statusBar`, `clipboard`, `picker`, `speech`, `openUrl`, `process`, `fs`, `host`.

Keep grants in host-owned policy for the app ID. Reapply the existing validated grant before activating an update, including after a signer rotates. A package manifest requests access and a certificate authorizes signing. Expanding a grant requires a separate host policy decision.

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

| Verification | Required evidence |
|---|---|
| CLI trust | `nsh verify <package> --root <root.pub>` accepts an intact fixture. Modified bytes, a foreign root, and an old key with `--revocations <list>` are rejected. Exercise a certificate outside its permitted app ID or signing window. |
| Persistence and health | With a single host state directory, accept build N, restart, and reject N–1. Verify the backend-specific acceptance timing with a broken first frame and then a higher authorized repair built from known-good code. Watch that the current screen or bundled fallback behaves as configured. |
| Revocation and offline | Try old, invalid, and expected newer revocation lists, then restart with the same state. Exercise offline with an eligible cached package, stale cached state, and already-revoked content. A refused list or stale network cache cannot enable a new package. |
| Capabilities and limits | Rotate the signer and activate a higher build requesting both an existing granted operation and a new one. The existing operation still works, the new operation is denied, and its native handler sees zero calls. A malformed grant fails before acceptance. Run a limit fixture with a deliberately small budget. |

- [ ] `root.secret` is offline; `*.secret` is git-ignored; `root.pub` is bundled in the host.
- [ ] Certificates use narrow `--apps` patterns and <=365 days; every release raises `build` and runs `nsh verify --root`.
- [ ] Revocation lists `--extend` the previous list and are fetched/applied before `openPackage`.
- [ ] Third-party manifests declare capabilities (reviewed), host sets grants + limits before load, and no sensitive native components are registered.
- [ ] Releases are tested with `nsh test` or packaged builds (hardened), not just `nsh run`.
- [ ] Verify an intact fixture with `nsh verify <package> --root <root.pub>`. Confirm rejection of a modified package, a package from a different root, and the old key after supplying `--revocations <list>`. A certificate must cover the package's **signing time**. Separately test denial of a newly requested host capability in the running host.
