#!/usr/bin/env python3
"""Create and validate a renamed macOS app COPY using a framework-aware adapter.

Usage: python3 app_test.py '/Applications/Example.app'
Repair a previously generated test copy:
  python3 app_test.py ~/Applications/LocalApp-Test.app --repair-signature
Original app is never modified. No processes, management rules, or OS security
settings are changed. This is a packaging experiment, not a detection guarantee.
Local hardened executables receive a per-process library-validation exception
needed by ad-hoc signing; the test copy has reduced library-loading restrictions.
"""
import argparse
import json
import os
from pathlib import Path
import plistlib
import re
import subprocess
import sys
import tempfile
import traceback

VERSION = "2.1"
LIBRARY_VALIDATION_EXCEPTION = "com.apple.security.cs.disable-library-validation"


def run(args, check=True):
    result = subprocess.run([str(a) for a in args], capture_output=True)
    if check and result.returncode:
        detail = (result.stderr or result.stdout).decode(errors="replace")
        raise RuntimeError("Command failed: " + repr([str(a) for a in args]) + "\n" + detail)
    return result


def read_plist(path):
    with path.open("rb") as f:
        return plistlib.load(f)


def write_plist(path, data):
    with path.open("wb") as f:
        plistlib.dump(data, f, fmt=plistlib.FMT_XML, sort_keys=False)


def resolve_executable(bundle, allow_codeless=False):
    """Infer an omitted key only when an executable can be selected unambiguously."""
    plist_path = bundle / "Contents/Info.plist"
    data = read_plist(plist_path)
    macos = bundle / "Contents/MacOS"
    value = data.get("CFBundleExecutable")
    if value is not None:
        if not isinstance(value, str) or not value or Path(value).name != value:
            raise RuntimeError("Invalid CFBundleExecutable in " + str(plist_path))
        executable = macos / value
        if not executable.is_file() or executable.is_symlink():
            raise RuntimeError("CFBundleExecutable points to a missing or non-regular file: "
                               + str(executable))
        return value
    candidates = sorted(p for p in macos.iterdir()
                        if p.is_file() and not p.is_symlink() and os.access(p, os.X_OK)) if macos.is_dir() else []
    preferred = [p for p in candidates if p.name == bundle.stem]
    if len(preferred) == 1:
        chosen = preferred[0]
    elif len(candidates) == 1:
        chosen = candidates[0]
    elif not candidates and allow_codeless:
        print("SKIP metadata-only helper (no executable): " + str(bundle), flush=True)
        return None
    else:
        names = ", ".join(p.name for p in candidates) or "none"
        raise RuntimeError("Missing CFBundleExecutable in " + str(plist_path)
                           + "; cannot choose an executable unambiguously. Candidates: " + names)
    print("INFER CFBundleExecutable: " + str(plist_path) + " -> " + chosen.name, flush=True)
    return chosen.name


def rebrand(app, name, bundle_id, adapter="electron"):
    """Only edit bundle metadata and matching executable/bundle filenames."""
    info_path = app / "Contents/Info.plist"
    original = read_plist(info_path)
    old_id = original.get("CFBundleIdentifier")
    if not isinstance(old_id, str) or not old_id:
        raise RuntimeError("Missing/invalid CFBundleIdentifier in " + str(info_path))
    main_exe = resolve_executable(app)
    changes = []
    frameworks = app / "Contents/Frameworks"
    helpers = sorted(frameworks.glob("*.app")) if frameworks.exists() and adapter == "electron" else []
    helpers = [h for h in helpers if not h.is_symlink() and " Helper" in h.stem]
    plans = []
    for helper in helpers:
        helper_exe = resolve_executable(helper, allow_codeless=True)
        if helper_exe is None:
            changes.append({"bundle": str(helper.relative_to(app)), "status": "skipped",
                            "reason": "metadata-only helper; no executable"})
            continue
        suffix = helper.stem[helper.stem.index(" Helper"):]
        new_name = name + suffix
        target = helper.with_name(new_name + ".app")
        if target != helper and target.exists():
            raise RuntimeError("Helper destination already exists: " + str(target))
        plans.append((helper, target, new_name, helper_exe))

    def edit_bundle(bundle, new_name, new_id, old_exe):
        plist_path = bundle / "Contents/Info.plist"
        data = read_plist(plist_path)
        if Path(old_exe).name != old_exe:
            raise RuntimeError("Unexpected executable name: " + str(old_exe))
        executable = bundle / "Contents/MacOS" / old_exe
        new_executable = executable.with_name(new_name)
        if not executable.is_file() or executable.is_symlink():
            raise RuntimeError("Expected a regular executable: " + str(executable))
        if new_executable != executable:
            if new_executable.exists():
                raise RuntimeError("Executable destination exists: " + str(new_executable))
            executable.rename(new_executable)
        changes.append({"bundle": str(bundle.relative_to(app)),
                        "old_id": data.get("CFBundleIdentifier"), "new_id": new_id,
                        "old_executable": old_exe, "new_executable": new_name})
        data.update(CFBundleName=new_name, CFBundleDisplayName=new_name,
                    CFBundleIdentifier=new_id, CFBundleExecutable=new_name)
        write_plist(plist_path, data)

    for index, (helper, target, helper_name, helper_exe) in enumerate(plans):
        old_helper_id = read_plist(helper / "Contents/Info.plist").get("CFBundleIdentifier", "")
        if not isinstance(old_helper_id, str):
            raise RuntimeError("Invalid CFBundleIdentifier in " + str(helper / "Contents/Info.plist"))
        helper_id = (bundle_id + old_helper_id[len(old_id):]
                     if old_helper_id.startswith(old_id + ".")
                     else bundle_id + ".helper" + str(index + 1))
        edit_bundle(helper, helper_name, helper_id, helper_exe)
        if helper != target:
            helper.rename(target)
    edit_bundle(app, name, bundle_id, main_exe)
    return changes


MACH_MAGICS = {b"\xfe\xed\xfa\xce", b"\xce\xfa\xed\xfe", b"\xfe\xed\xfa\xcf",
               b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe", b"\xbe\xba\xfe\xca",
               b"\xca\xfe\xba\xbf", b"\xbf\xba\xfe\xca"}


def read_entitlements(path):
    ent = run(["/usr/bin/codesign", "-d", "--entitlements", ":-", path])
    raw = ent.stdout.strip()
    if not raw:
        return {}
    start = raw.find(b"<?xml")
    if start >= 0:
        end = raw.find(b"</plist>", start)
        if end < 0:
            raise RuntimeError("Incomplete entitlements: " + str(path))
        raw = raw[start:end + len(b"</plist>")]
    data = plistlib.loads(raw)
    if not isinstance(data, dict):
        raise RuntimeError("Unexpected entitlements: " + str(path))
    return data


def is_process_target(path):
    if path.is_dir():
        return path.suffix in {".app", ".xpc"} and (path / "Contents/MacOS").is_dir()
    kind = run(["/usr/bin/file", "-b", path]).stdout.decode(errors="replace")
    return "Mach-O" in kind and "executable" in kind


def signing_entitlements(path, original, runtime, apply_exception=True):
    entitlements = dict(original or {})
    # A local ad-hoc signature has no developer Team ID. A hardened process
    # therefore needs this per-process exception to load the test frameworks.
    # No machine-wide security settings or management rules are changed.
    if apply_exception and runtime and is_process_target(path):
        entitlements[LIBRARY_VALIDATION_EXCEPTION] = True
    return entitlements


def signing_targets(app):
    candidates = {app}
    binaries = set()
    for root, dirs, files in os.walk(app, followlinks=False):
        root = Path(root)
        dirs[:] = [d for d in dirs if not (root / d).is_symlink()]
        for name in dirs:
            path = root / name
            if path.suffix in {".app", ".framework", ".xpc", ".bundle"}:
                candidates.add(path)
        for name in files:
            path = root / name
            if path.is_symlink() or not path.is_file():
                continue
            with path.open("rb") as f:
                magic = f.read(4)
            if magic in MACH_MAGICS:
                kind = run(["/usr/bin/file", "-b", path]).stdout.decode(errors="replace")
                if "Mach-O" in kind and any(k in kind for k in ("executable", "shared library", "bundle")):
                    candidates.add(path)
                    binaries.add(path)
    # codesign may treat a bundle's main executable as the bundle itself.
    # Sign sibling sidecars before that executable, even at the same depth.
    primary_executables = set()
    for bundle in candidates:
        if not bundle.is_dir():
            continue
        plist_path = bundle / ("Resources/Info.plist" if bundle.suffix == ".framework" else "Contents/Info.plist")
        if plist_path.is_file():
            data = read_plist(plist_path)
            executable = data.get("CFBundleExecutable")
            if isinstance(executable, str) and executable and Path(executable).name == executable:
                binary = bundle / executable if bundle.suffix == ".framework" else bundle / "Contents/MacOS" / executable
                primary_executables.add(binary.resolve())
    result = []
    # Capture ALL original entitlements before changing any signatures.
    for path in sorted(candidates, key=lambda p: (-len(p.parts),
                                                 1 if p.resolve() in primary_executables else 0,
                                                 str(p))):
        display = run(["/usr/bin/codesign", "-d", "--verbose=4", path], check=False)
        if display.returncode and path not in binaries and path != app:
            continue
        metadata = (display.stderr + display.stdout).decode(errors="replace")
        entitlements = None
        if display.returncode == 0:
            entitlements = read_entitlements(path)
        match = re.search(r"^Identifier=(.+)$", metadata, re.MULTILINE)
        result.append((path, entitlements, "(runtime" in metadata or ",runtime" in metadata,
                       match.group(1) if match else None))
    return result


def resign(app, work, identity="-", library_validation="auto"):
    targets = signing_targets(app)
    exceptions = []
    for index, (path, entitlements, runtime, identifier) in enumerate(targets):
        entitlements = signing_entitlements(path, entitlements, runtime,
                                           identity == "-" and library_validation == "auto")
        if runtime and entitlements.get(LIBRARY_VALIDATION_EXCEPTION) is True:
            exceptions.append(path)
        args = ["/usr/bin/codesign", "--force", "--sign", identity, "--timestamp=none"]
        if runtime:
            args += ["--options", "runtime"]
        if entitlements:
            ent_path = work / ("entitlements-%04d.plist" % index)
            write_plist(ent_path, entitlements)
            args += ["--entitlements", ent_path]
        # Bundles derive their signing identifier from their own Info.plist.
        if path.is_file() and identifier:
            args += ["--identifier", identifier]
        args.append(path)
        run(args)
        if index % 25 == 0 or index + 1 == len(targets):
            print("Signing %d/%d" % (index + 1, len(targets)), flush=True)
    run(["/usr/bin/codesign", "--verify", "--deep", "--strict", "--verbose=2", app])
    # Check final signatures, after outer bundles have been signed as well.
    for path in exceptions:
        if read_entitlements(path).get(LIBRARY_VALIDATION_EXCEPTION) is not True:
            raise RuntimeError("Required test-library entitlement missing after signing: " + str(path))
    (work / "signing-report.json").write_text(json.dumps({
        "script_version": VERSION, "signed_items": len(targets),
        "signing_identity": identity, "library_validation_mode": library_validation,
        "library_validation_exception": [str(p.relative_to(app)) for p in exceptions],
        "signature_verification": "passed", "entitlement_verification": "passed",
        "launch_test": "not_performed", "policy_test": "not_performed"
    }, indent=2) + "\n")
    return len(targets)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--name", default="LocalApp-Test")
    parser.add_argument("--bundle-id", default="local.apptest.copy")
    parser.add_argument("--destination", type=Path)
    parser.add_argument("--adapter", choices=("auto", "electron", "tauri", "generic-main-only"), default="auto")
    parser.add_argument("--tauri-config", type=Path, help="Optional source config for Tauri v1/v2 audit; never patched into a compiled binary")
    parser.add_argument("--identity", default="-", help="Local signing identity; '-' means ad-hoc.")
    parser.add_argument("--library-validation", choices=("auto", "preserve"), default="auto")
    parser.add_argument("--allow-legacy-test", action="store_true",
                        help="Allow repair of an older test copy without a generated manifest.")
    parser.add_argument("--repair-signature", action="store_true",
                        help="Repair signatures IN PLACE on the previously generated test app only.")
    args = parser.parse_args()
    print("app_test.py v" + VERSION, flush=True)
    if sys.platform != "darwin":
        parser.error("Run this script on the test Mac.")
    if os.geteuid() == 0:
        parser.error("Run as your regular user, without sudo.")
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9-]*", args.name):
        parser.error("Use an ASCII name containing letters, digits, and hyphens.")
    if not re.fullmatch(r"[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+", args.bundle_id):
        parser.error("Invalid bundle identifier.")
    src = args.source.expanduser().resolve(strict=True)
    if src.suffix != ".app" or not (src / "Contents/Info.plist").is_file():
        parser.error("Source must be an existing .app bundle.")
    if args.repair_signature:
        info = read_plist(src / "Contents/Info.plist")
        marker_path = src / "Contents/Resources/app-test-manifest.json"
        marker = json.loads(marker_path.read_text()) if marker_path.is_file() else {}
        if (src.name != args.name + ".app"
                or info.get("CFBundleIdentifier") != args.bundle_id
                or info.get("CFBundleExecutable") != args.name
                or not args.bundle_id.startswith("local.")):
            parser.error("Repair accepts only the generated local test app; original app refused.")
        if not args.allow_legacy_test and (marker.get("created_by") != "mac-app-disposition"
                or marker.get("test_bundle_id") != args.bundle_id):
            parser.error("Generated test manifest missing or mismatched; original app refused.")
        if args.destination:
            parser.error("--destination cannot be used with --repair-signature.")
        work = Path(tempfile.mkdtemp(prefix="app-test-repair-", dir=src.parent))
        print("Repairing test-copy signatures: " + str(src), flush=True)
        print("Diagnostic directory: " + str(work), flush=True)
        try:
            snapshot = None
            if marker.get("adapter") == "tauri" or args.adapter == "tauri":
                from tauri_support import payload_snapshot, verify_payload
                snapshot = payload_snapshot(src, args.name)
            resign(src, work, args.identity, args.library_validation)
            if snapshot is not None:
                preservation = verify_payload(src, snapshot, args.name, after_signing=True)
                (work / "tauri-preservation.json").write_text(json.dumps(preservation, indent=2) + "\n")
            print("DONE: " + str(src))
            print("Report: " + str(work / "signing-report.json"))
            print("Signature and test-library entitlements verified. Launch still requires testing.")
            return 0
        except Exception as exc:
            diagnostic = work / "error-diagnostic.txt"
            diagnostic.write_text(traceback.format_exc())
            print("FAILED: " + str(exc), file=sys.stderr)
            print("Error detail: " + str(diagnostic), file=sys.stderr)
            return 1
    from inspect_app import inventory
    inspection = inventory(src, args.tauri_config)
    if not inspection["copy_test"]["automatic_eligible"]:
        parser.error("Copy adaptation needs source/framework-specific work: "
                     + "; ".join(inspection["copy_test"]["blockers"]))
    adapter = inspection["copy_test"]["adapter"] if args.adapter == "auto" else args.adapter
    if adapter == "electron" and inspection["framework"] != "electron":
        parser.error("Electron adapter requires a detected Electron Framework.framework.")
    if args.tauri_config and adapter != "tauri":
        parser.error("--tauri-config requires the Tauri adapter; the detected package uses another framework.")
    if adapter == "tauri":
        if inspection["framework"] not in {"tauri", "native-or-unknown"}:
            parser.error("Tauri adapter conflicts with detected framework: " + inspection["framework"])
        tauri = inspection["tauri"]
        if tauri["missing_declared_sidecars"]:
            parser.error("Declared Tauri sidecars missing from Contents/MacOS: " + repr(tauri["missing_declared_sidecars"]))
        config_id = tauri["config"]["identifier"] if tauri["config"] else None
        if config_id and config_id != inspection["bundle"]["CFBundleIdentifier"]:
            parser.error("Tauri config identifier does not match this app; provide the matching effective configuration.")
        print("Tauri: preserving sidecar names and resource paths; compiled config/updater are unchanged.", flush=True)
    print("Adapter: " + adapter + "; detected framework: " + inspection["framework"], flush=True)
    dst = (args.destination or Path.home() / "Applications" / (args.name + ".app")).expanduser().absolute()
    if dst.suffix != ".app" or dst.stem != args.name:
        parser.error("Destination filename must be " + args.name + ".app")
    resolved_dst = dst.resolve()
    if resolved_dst == src or src in resolved_dst.parents:
        parser.error("Destination must be outside the original app.")
    if dst.exists() or dst.is_symlink():
        parser.error("Destination already exists; choose a new --name or --destination.")
    dst.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="app-test-build-", dir=dst.parent))
    copy = work / (args.name + ".app")
    print("Creating copy; source is unchanged. Work directory: " + str(work), flush=True)
    try:
        run(["/usr/bin/ditto", src, copy])
        tauri_snapshot = None
        if adapter == "tauri":
            from tauri_support import payload_snapshot, verify_payload
            old_exe = resolve_executable(copy)
            tauri_snapshot = payload_snapshot(copy, old_exe)
        changes = rebrand(copy, args.name, args.bundle_id, adapter)
        if tauri_snapshot is not None:
            verify_payload(copy, tauri_snapshot, args.name)
        resources = copy / "Contents/Resources"
        resources.mkdir(exist_ok=True)
        marker_path = resources / "app-test-manifest.json"
        if marker_path.exists():
            existing_marker = json.loads(marker_path.read_text())
            if not isinstance(existing_marker, dict) or existing_marker.get("created_by") != "mac-app-disposition":
                raise RuntimeError("Generated marker would overwrite an application resource: " + str(marker_path))
        (resources / "app-test-manifest.json").write_text(json.dumps({
            "created_by": "mac-app-disposition", "script_version": VERSION,
            "source_app": str(src), "test_bundle_id": args.bundle_id,
            "test_name": args.name, "adapter": adapter
        }, indent=2) + "\n")
        count = resign(copy, work, args.identity, args.library_validation)
        tauri_preservation = (verify_payload(copy, tauri_snapshot, args.name, after_signing=True)
                              if tauri_snapshot is not None else None)
        # Do not overwrite a destination created while the build was running.
        if dst.exists() or dst.is_symlink():
            raise RuntimeError("Destination appeared while building: " + str(dst))
        copy.rename(dst)
        report = {"script_version": VERSION, "source": str(src), "destination": str(dst), "changes": changes,
                  "signed_items": count, "signature_verification": "passed",
                  "launch_test": "not_performed", "policy_test": "not_performed",
                  "adapter": adapter, "source_inspection": inspection,
                  "tauri_preservation": tauri_preservation,
                  "signing": "local test signature; original developer identity is not retained"}
        (work / "build-report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
        print("DONE: " + str(dst))
        print("Report: " + str(work / "build-report.json"))
        print("Signature verified. Launch and policy behavior still require testing.")
        print("Launch: /usr/bin/open " + repr(str(dst)))
    except Exception as exc:
        diagnostic = work / "error-diagnostic.txt"
        diagnostic.write_text(traceback.format_exc())
        print("FAILED: " + str(exc), file=sys.stderr)
        print("Error detail: " + str(diagnostic), file=sys.stderr)
        print("Original app unchanged. Diagnostic files retained at: " + str(work), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
