# mac-app-disposition

**A Codex skill for adapting macOS app identities to help avoid rule-based forced termination by system or management software.**

[中文](README.md) · [Skill](skills/mac-app-disposition/SKILL.md) · [MIT](LICENSE)

## Why this exists

Some system or management utilities monitor running applications, match their rules, and terminate the matching process by PID. An app can be repeatedly interrupted during normal use, with little more than a `kill pid:12345,name:Example.app` entry left in the log.

This project grew out of trying to avoid those repeated forced terminations by changing the app identities a rule might recognize. Renaming the outer `.app` directory can be insufficient: executable names, paths, Bundle IDs and helper processes may still participate in matching.

Changing those identities also introduces practical problems: broken helper discovery, invalid signatures, Team ID library-validation failures, and Tauri sidecar or resource-path issues. The skill packages that whole workflow into reversible test-copy adaptation, signing repair and separate runtime/control checks.

Effectiveness depends on the actual matching mechanism. The tool does not make a process immune to SIGKILL or guarantee that every monitoring or application-control system will stop recognizing it.

## How it works

- Inspect executable paths, Bundle IDs, nested code, signatures, entitlements, and termination logs.
- Select an Electron, Tauri, or generic main-bundle adapter.
- Rename an independent test copy while preserving the original app and user data.
- Re-sign nested code in dependency order and check the effective entitlements.
- Keep structural, signature, runtime, and application-control results separate.

Use it on applications and test environments you are authorized to modify.

## Install

Requires Git and Python 3.9+. App adaptation requires macOS and its built-in signing tools. TOML inspection requires Python 3.11+.

```bash
git clone https://github.com/DamomHd/mac-app-disposition.git
cd mac-app-disposition
python3 scripts/install_skill.py
```

The installer uses `${CODEX_HOME:-~/.codex}/skills/mac-app-disposition`. It refuses an existing destination unless `--update` is supplied; updates retain a backup.

Then ask Codex:

> `/Applications/Example.app` is repeatedly killed by a system utility. Use `$mac-app-disposition` to inspect its runtime identity, create an appropriate identity-adjusted test copy, repair signing, and check whether it is still terminated.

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
