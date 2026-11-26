#!/usr/bin/env python3
"""Read-only macOS app inventory and log classification. Python standard library only."""
import argparse
import json
import os
from pathlib import Path
import plistlib
import platform
import subprocess
import sys
from tauri_support import inspect_tauri


RESTRICTED_ENTITLEMENTS = (
    "com.apple.application-identifier", "application-identifier",
    "com.apple.developer.team-identifier", "keychain-access-groups",
    "com.apple.security.application-groups", "com.apple.security.app-sandbox",
)


def command(args):
    try:
        p = subprocess.run([str(a) for a in args], capture_output=True, timeout=30)
        return {"available": p.returncode == 0, "returncode": p.returncode,
                "stdout": p.stdout.decode(errors="replace"),
                "stderr": p.stderr.decode(errors="replace")}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"available": False, "error": str(exc), "stdout": "", "stderr": ""}


def classify_log(text):
    t = text.lower()
    if any(s in t for s in ("different team ids", "not valid for use in process using library validation",
                             "mapped file has no team id")):
        return {"category": "library_validation_failure", "confidence": "high",
                "meaning": "dyld rejected a library signature; launching failed before normal operation"}
    if "namespace codesigning" in t or "code signature invalid" in t or "invalid page" in t:
        return {"category": "code_signature_failure", "confidence": "medium"}
    if "library not loaded:" in t or "namespace dyld" in t:
        return {"category": "dyld_failure", "confidence": "high",
                "meaning": "Inspect the Reason line: missing file, architecture, or signing failure"}
    if "kill pid:" in t:
        return {"category": "external_termination_log", "confidence": "medium",
                "meaning": "A logger reports a kill; the matching fields and logging process remain unknown"}
    if "sigkill" in t:
        return {"category": "sigkill_origin_unknown", "confidence": "high",
                "meaning": "The signal alone does not identify the sender or prove application-control action"}
    if "sigabrt" in t or "sigsegv" in t or "exc_bad_access" in t:
        return {"category": "application_crash", "confidence": "medium"}
    return {"category": "unclassified", "confidence": "low"}


def inventory(app, tauri_config=None):
    app = app.expanduser().resolve(strict=True)
    if app.suffix != ".app":
        raise ValueError("Inspect an installed .app; installer filenames are not runtime identities.")
    info_path = app / "Contents/Info.plist"
    with info_path.open("rb") as f:
        info = plistlib.load(f)
    if not isinstance(info, dict):
        raise ValueError("Info.plist must contain a dictionary: " + str(info_path))
    bundle_info = {k: info.get(k) for k in (
        "CFBundleName", "CFBundleDisplayName", "CFBundleIdentifier", "CFBundleExecutable",
        "CFBundleShortVersionString", "CFBundlePackageType")}
    nested = []
    markers = []
    blockers = []
    for root, dirs, files in os.walk(app, followlinks=False):
        root = Path(root)
        for name in dirs + files:
            path = root / name
            if path.is_symlink():
                target = os.readlink(path)
                resolved = path.resolve(strict=False)
                if os.path.isabs(target):
                    blockers.append("absolute symlink requires relocation: " + str(path.relative_to(app)))
                elif resolved != app and app not in resolved.parents:
                    blockers.append("external symlink: " + str(path.relative_to(app)))
        dirs[:] = [d for d in dirs if not (root / d).is_symlink()]
        for name in dirs:
            path = root / name
            rel = str(path.relative_to(app))
            if path.suffix in {".app", ".framework", ".xpc", ".appex", ".systemextension", ".dext"}:
                nested.append(rel)
            if name == "Electron Framework.framework": markers.append("electron")
            if name.startswith("Qt") and name.endswith(".framework"): markers.append("qt")
            if "python" in name.lower() and name.endswith(".framework"): markers.append("python")
            if name == "FlutterMacOS.framework": markers.append("flutter")
            if path.suffix in {".appex", ".systemextension", ".dext"}:
                blockers.append("identity-coupled extension: " + rel)
        for name in files:
            low = name.lower()
            if low.endswith(".jar") or low in {"libjvm.dylib", "java"}: markers.append("java")
            if "libpython" in low: markers.append("python")
            if low in {"libhostfxr.dylib", "libcoreclr.dylib"}: markers.append("dotnet")
    tauri = inspect_tauri(app, info, tauri_config)
    if tauri["detected"]:
        markers.append("tauri")
    kinds = sorted(set(markers))
    framework = ("electron" if "electron" in kinds else "tauri" if "tauri" in kinds
                 else kinds[0] if len(kinds) == 1 else "native-or-unknown")
    if (app / "Contents/_MASReceipt/receipt").exists(): blockers.append("Mac App Store receipt")
    if (app / "Contents/embedded.provisionprofile").exists(): blockers.append("embedded provisioning profile")
    for rel in ("Contents/Library/LaunchServices", "Contents/Library/LoginItems"):
        p = app / rel
        if p.is_dir() and any(p.iterdir()): blockers.append("registered helper or login item: " + rel)
    if info.get("SMPrivilegedExecutables"): blockers.append("SMPrivilegedExecutables identity requirements")
    if str(app).startswith(("/System/", "/Library/Apple/")): blockers.append("protected system location")
    signature = {"available": False, "reason": "macOS commands not available on this platform"}
    entitlements = {}
    processes = {"available": False, "items": []}
    if sys.platform == "darwin":
        result = command(["/usr/bin/codesign", "-dv", "--verbose=4", app])
        raw = result["stdout"] + result["stderr"]
        signature = {"available": result["available"]}
        for line in raw.splitlines():
            if line.startswith(("Identifier=", "TeamIdentifier=", "Authority=", "CodeDirectory ")):
                key, _, value = line.partition("=")
                signature.setdefault(key, []).append(value)
        if not result["available"]: signature["diagnostic"] = raw or result.get("error")
        ent = command(["/usr/bin/codesign", "-d", "--entitlements", ":-", app])
        if ent["available"] and ent["stdout"].strip():
            try:
                entitlements = plistlib.loads(ent["stdout"].encode())
                if not isinstance(entitlements, dict): entitlements = {}
            except (ValueError, plistlib.InvalidFileException):
                blockers.append("entitlement extraction needs manual review")
        ps = command(["/bin/ps", "-axo", "pid=,ppid=,comm="])
        processes["available"] = ps["available"]
        if ps["available"]:
            for line in ps["stdout"].splitlines():
                fields = line.strip().split(None, 2)
                if len(fields) == 3 and fields[2].startswith(str(app) + "/"):
                    processes["items"].append({"pid": fields[0], "ppid": fields[1], "executable": fields[2]})
        else:
            processes["diagnostic"] = ps["stderr"] or ps.get("error")
    for key, value in entitlements.items():
        if value and (key in RESTRICTED_ENTITLEMENTS or key.startswith("com.apple.developer.")):
            blockers.append("identity-coupled entitlement: " + key)
    adapter = framework if framework in {"electron", "tauri"} else "generic-main-only"
    system_version = command(["/usr/bin/sw_vers", "-productVersion"]) if sys.platform == "darwin" else {}
    executable = info.get("CFBundleExecutable")
    executable_path = app / "Contents/MacOS" / executable if isinstance(executable, str) else None
    architecture = command(["/usr/bin/file", "-b", executable_path]) if executable_path and executable_path.is_file() else {}
    return {"schema_version": 1, "path": str(app), "bundle": bundle_info,
            "environment": {"platform": sys.platform, "machine": platform.machine(),
                            "macos_version": system_version.get("stdout", "").strip()},
            "executable_description": architecture.get("stdout", "").strip(),
            "framework": framework, "framework_markers": kinds, "tauri": tauri,
            "nested_code": sorted(nested), "signature": signature,
            "entitlements": entitlements, "processes": processes,
            "copy_test": {"adapter": adapter, "automatic_eligible": not blockers,
                          "blockers": sorted(set(blockers))},
            "verification": {"launch": "not_tested", "application_control": "not_tested"}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    parser.add_argument("--log", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--tauri-config", type=Path, help="Optional Tauri source config for evidence and sidecar audit")
    args = parser.parse_args()
    try:
        data = inventory(args.app, args.tauri_config)
        if args.log:
            data["log_assessment"] = classify_log(args.log.read_text(errors="replace"))
        text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
        if args.output:
            # Create only; do not overwrite an earlier investigation.
            with args.output.expanduser().open("x") as f: f.write(text)
        print(text, end="")
    except Exception as exc:
        print("Inspection failed: " + str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
