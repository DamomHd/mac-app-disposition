# mac-app-disposition

**A Codex skill and Python toolkit for macOS app diagnostics, reversible test-copy rebranding, and signing repair.**

[中文](README.md) · [Skill](skills/mac-app-disposition/SKILL.md) · [MIT](LICENSE)

## What it does

- Inspect executable paths, Bundle IDs, nested code, signatures, entitlements, and termination logs.
- Select an Electron, Tauri, or generic main-bundle adapter.
- Rename an independent test copy while preserving the original app and user data.
- Re-sign nested code in dependency order and check the effective entitlements.
- Keep structural, signature, runtime, and application-control results separate.

It cannot make a process immune to SIGKILL or guarantee that a rename avoids an unknown matching rule. Use it on applications and test environments you are authorized to modify.

## Install

Requires Git and Python 3.9+. App adaptation requires macOS and its built-in signing tools. TOML inspection requires Python 3.11+.

```bash
git clone https://github.com/DamomHd/mac-app-disposition.git
cd mac-app-disposition
python3 scripts/install_skill.py
```

The installer uses `${CODEX_HOME:-~/.codex}/skills/mac-app-disposition`. It refuses an existing destination unless `--update` is supplied; updates retain a backup.

Then ask Codex:

> Use `$mac-app-disposition` to inspect `/Applications/Example.app`, create an appropriate test copy, repair signing, and report each verification stage.

## CLI examples

```bash
python3 skills/mac-app-disposition/scripts/inspect_app.py "/Applications/Example.app"

python3 skills/mac-app-disposition/scripts/app_test.py "/Applications/Example.app" \
  --name LocalApp-Test --bundle-id local.apptest.copy

python3 skills/mac-app-disposition/scripts/app_test.py "/Applications/Example.app" \
  --adapter tauri --name LocalApp-Test --bundle-id local.apptest.copy
```

The default output is `~/Applications/LocalApp-Test.app`; an existing target is never overwritten. `DONE` means construction and static verification completed, not that runtime behavior passed.

## Framework coverage

| Framework | Adapter scope |
|---|---|
| Electron | Main bundle and identified Helper names, executables and Bundle IDs |
| Tauri v1/v2 | Main identity, sidecar/resource preservation, config/updater audit, source-build overlays |
| Native, Qt, Java, Python, Flutter, .NET | Inspection and generic main-bundle adaptation; preserve unknown runtime layouts |
| Receipts, restricted identities, registered services, system extensions | Detect constraints and route to source/vendor/rule-specific handling |

For Tauri, compiled runtime configuration is not rewritten by changing Info.plist. Sidecar filenames are preserved. A v2 source overlay setting `createUpdaterArtifacts=false` does not disable the runtime updater. See the [Tauri reference](skills/mac-app-disposition/references/tauri.md).

Local ad-hoc signing cannot retain the original vendor's Team ID. Hardened test processes receive a per-process Library Validation exception by default, reducing that copy's library-loading restrictions. Use `--identity` for a suitable existing identity or `--library-validation preserve` to keep the original configuration. System-wide security settings are not changed.

## Evidence and limits

- 22 regression tests passed locally.
- Real compiled native and Electron-shaped fixtures passed signing and dynamic-library tests; these are not full production Electron applications.
- A real Tauri 2.11.5 fixture passed resource_dir resolution, resource reads, sidecar execution, rebranding and signature repair.
- Full Tauri/Wry initialization aborted with SIGABRT; the cause remains unresolved. GUI validation has not passed.
- Tauri v1 currently has config-overlay and structural coverage, not a validated v1 GUI.
- Tested environment: macOS 15.7.9, x86_64. Other environments need their own validation.

Copies are not automatically isolated from app-specific account, data-directory, Keychain, protocol, plugin, or updater behavior.

## Tests

```bash
python3 -m unittest discover -s skills/mac-app-disposition/scripts -p 'test_*.py'
python3 skills/mac-app-disposition/scripts/test_app_tools.py --macos-smoke
```

The second command requires macOS and Xcode Command Line Tools. A reproducible [Tauri fixture](skills/mac-app-disposition/assets/tauri-smoke) is included for offline builds when the Rust dependency cache is available.

See [CONTRIBUTING.md](CONTRIBUTING.md) and [LICENSE](LICENSE).
