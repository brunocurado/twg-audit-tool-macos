# TWG Audit Tool 3.3.5 — Apple silicon (arm64) rebuild

## Download

**Latest package:** [Releases →](https://github.com/brunocurado/twg-audit-tool-macos/releases/latest) — download `TWG-Audit-Tool-3.3.5-arm64-submission.zip`

SHA-256 of the current zip: `918e80c8ec44e4943111ddab227f4222714f5f8ba2d21d92fbc55104ac0fbf15`

---


**Package for internal approval — 18 December 2026**

## Why this exists

The current macOS build of TWG Audit Tool (3.3.5) is an Intel-only application: an
`x86_64` Electron 15.5.7 app. On Apple silicon Macs it runs only through Rosetta 2.

Apple's published schedule ends Rosetta 2 as a general-purpose layer with macOS 27:
from macOS 28 (expected autumn 2027) only a limited subset remains, for certain legacy
games. macOS 27.4 already shows a system warning when the app is launched:

> "This version of TWG-Audit-Tool includes a component that will not work with a future
> release of macOS. Learn how to update to an Apple silicon version."

Two more things in the current build are already broken:

- On every launch the app runs its electron-updater check against `github.com/briantwg/at`
  (`app-update.yml`). That repository no longer exists (HTTP 404), so an
  "Application Update Error" dialog is displayed at startup.
- A third-party SDK ("Electrolytic", analytics/push, host `api.electrolytic.app`) is
  initialised at startup and retries its connection every 5 seconds for the life of
  the app. The domain no longer resolves.

## What this package contains

- `README.md` — this document.
- `SHA256SUMS.txt` — checksums for the files below.
- `TWG-Audit-Tool.app/` — the rebuilt application (arm64).
- `tools/build.py`, `tools/entitlements.plist` — the repack/sign script and entitlements
  used to produce the bundle (for review; inputs are listed under "Rebuild").
- `tools/ui/glass.css`, `tools/ui/glass.js` — the Liquid Glass presentation layer.

## What was changed

The rebuild is a **drop-in replacement** for 3.3.5: same version string, same bundle
identifier (`com.electron.audittoolapp`), same data directory
(`~/Library/Application Support/TWG-Audit-Tool`), same endpoints (`twgaudit.com`),
same login, system collection, network test, report format and submission code.

| | original 3.3.5 | rebuild |
|---|---|---|
| Architecture | x86_64 (Intel only) | **arm64** (Apple silicon) |
| Electron runtime | 15.5.7 (2021, EOL) | **45.8.1** (current stable, Dec 2026) |
| Version / bundle id | 3.3.5 / com.electron.audittoolapp | same |
| Update check | GitHub `briantwg/at` → 404, error dialog every launch | removed |
| Electrolytic SDK | unreachable, retries every 5 s | inert stub (no network) |
| Signing | Developer ID (Team KSG336AM3W), notarized | ad-hoc + hardened runtime (not notarized) |
| Interface | original flat teal/white UI | **Liquid Glass** refresh (presentation only, see below) |

### app.asar — 5 files differ (3 modified, 2 added); the other 275 original files are byte-identical

- Original `app.asar` SHA-256: `37149349aacfbb2afb9ae8491b87522946949b89e41fc54f7b4b418f30a55352`
- Rebuilt `app.asar` SHA-256: `85796fcd40dc4db84f5c7f03d1b4d6d5823e4dc5bdcb5d375f4ea745565e9527`

1. `background.js` (Electron main process) — three string-level edits:
   - `w.setFeedURL({provider:"github",repo:"at",owner:"briantwg"})` → `void 0`
   - `n.app.on("ready",async()=>{w.checkForUpdates(),R()})` → `n.app.on("ready",async()=>{R()})`
   - `const _=r(320)({appKey:"ioocllpIHrJ0WZTCZBen"});_.analytics.enable(!0).use(n.app).report();`
     → an inert stub of the same shape (`on`/`off` no-ops, `analytics.enable().use().report()`
     chainable no-ops, `configs.get()` returns `[]`). The rest of the Electrolytic callback
     code stays in the bundle but is never invoked.
2. `node_modules/keytar/build/Release/keytar.node` — native module:
   x86_64 Mach-O → the official `keytar` v7.9.0 N-API v3 darwin-arm64 prebuild
   (github.com/atom/node-keytar, tag v7.9.0). Same keytar version and API; keychain
   service and account names unchanged (`AuditToolCredentials`).
3. `index.html` — linked the Liquid Glass stylesheet/script after the original CSS.
4. `css/glass.css` (new) and `js/glass.js` (new) — the Liquid Glass presentation layer.
5. `background.js` — the main window now also requests native vibrancy (see below).

### Liquid Glass interface refresh (18 Dec 2026)

A purely presentational pass over the existing screens; no application logic, endpoint,
report format or storage was touched.

- `css/glass.css` (new, loaded after the original stylesheet): translucent glass cards,
  capsule buttons, glass inputs and checkbox, SF Pro typography, frosted results title
  bar and new ocean-glass gradients; the old login cover photograph is replaced by the
  gradient panel. All copy and layout structure stay as they were.
- `js/glass.js` (new, ~30 lines): keeps the password "eye" button centred on the
  password field after the layout change.
- `background.js`: the main BrowserWindow is created with `transparent: true`,
  `vibrancy: "hud"`, `visualEffectState: "active"`, `backgroundColor: "#00000000"`, so
  the window uses the native macOS vibrancy material behind the page.
- Window size (480×624), routes, states and flows are unchanged. The results document
  (and the exported PDF) keep the original layout.
- The layer is separable: `build.py --no-glass` builds the same package without it.

### Electron runtime and Info.plist

- Electron Framework 15.5.7 → 45.8.1, official darwin-arm64 distribution
  (`electron-v45.8.1-darwin-arm64.zip` from github.com/electron/electron/releases,
  SHA-256 `953b6663354bfe9cc51a2a75eb272d1f661a5c508bb0dab0f00cc94325d595ac`).
- The app's Info.plist: bundle id, name, short version (3.3.5) and the existing
  usage descriptions (Bluetooth, camera, microphone) and ATS policy are preserved from
  the original; `ElectronAsarIntegrity` is recomputed for the new `app.asar`; Electron's
  own Info.plist defaults for 45.8.1 apply (`LSMinimumSystemVersion` 13.0).
- `Contents/Resources/app-update.yml` is not shipped (no updater feed).

### Signing

- Signed ad-hoc with hardened runtime and Electron's standard entitlements
  (`allow-jit`, `allow-unsigned-executable-memory`, `allow-dyld-environment-variables`,
  `disable-library-validation`).
- **Not signed with TalentWorldGroup's Developer ID and not notarized** — that
  certificate (Developer ID Application: Andrew Harmati, Team KSG336AM3W) was not
  available. The bundle is re-signable as-is; see "For TalentWorldGroup to finish".
- Downloaded copies are quarantined by Gatekeeper (right-click → Open, or re-sign).
  Copies built/copied locally open normally.

## Verification performed

17 Dec 2026, macOS 27.4, MacBook Pro (M1 Pro).

- `codesign --verify --strict` OK; `lipo -archs` = arm64; bundle id unchanged.
- Launches to the landing screen; login screen renders; the macOS Keychain auto-fill
  (`AuditToolCredentials`) works; the results preview window opens.
- End-to-end audit flow exercised with a test variant in which only the final report
  POST (`/reports/submit/mac`) was replaced by a locally resolved promise: login,
  system collection, ping, download and upload speed test all ran for real, the
  progress screens completed, the results screen opened and the PDF report was
  produced (`Report_(17-Dec-2026).pdf`). **Nothing was sent to twgaudit.com in that
  test.**
- The live report submission was NOT exercised from this rebuild (it would create a
  real audit record). The submission code path itself is unchanged.
- Launch logs show no update check and no Electrolytic activity with the rebuild.
- Liquid Glass build re-checked 18 Dec 2026: landing, login, progress (step) and results
  screens reviewed with the native vibrancy on; the goHome → preview-window flow works.

## For TalentWorldGroup to finish

1. Re-sign and notarize with the TalentWorldGroup Developer ID and distribute; or
   apply the same changes to the internal source and build there.
2. If in-app updating is still wanted, point electron-updater at a maintained release
   channel instead of the removed GitHub repository.
3. Decide whether the Electrolytic SDK should be reinstated (it is inert in this
   build) or dropped from source.
4. Long-term fix: apply the same changes in the source project (Electron upgrade and
   arm64 native build) rather than shipping a repacked bundle. This package
   demonstrates the existing app code runs unchanged on Electron 45 / arm64.
5. Version: kept at 3.3.5 so the bundle is a drop-in replacement; bump at release if
   desired.

## Rebuild

Inputs:

- original `app.asar`, `Info.plist` and `icon.icns` from the 3.3.5 macOS build
- `electron-v45.8.1-darwin-arm64.zip` (URL and SHA-256 above)
- `keytar-v7.9.0-napi-v3-darwin-arm64.tar.gz` (github.com/atom/node-keytar/releases/tag/v7.9.0)

`tools/build.py` reads the original asar, applies the `background.js` edits (updater,
Electrolytic, vibrancy), injects the Liquid Glass layer from `tools/ui/` into the asar
(`css/glass.css`, `js/glass.js` and the `index.html` link), swaps `keytar.node`, writes
the asar with per-file integrity, copies Electron.app with renamed helpers and the
original icon, updates Info.plist (bundle fields, usage descriptions,
`ElectronAsarIntegrity`), and signs ad-hoc inside-out (hardened runtime +
`tools/entitlements.plist`).

```bash
ELECTRON_APP=/path/to/Electron.app KEYTAR_ARM64=/path/to/keytar.node \
  python3 tools/build.py --orig-asar orig/app.asar --orig-plist orig/Info.plist \
  --orig-icon orig/icon.icns --out dist/TWG-Audit-Tool.app
```
