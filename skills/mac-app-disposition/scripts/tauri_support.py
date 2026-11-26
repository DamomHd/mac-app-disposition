#!/usr/bin/env python3
"""Tauri package evidence, sidecar/resource preservation, and source-config overlays."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import stat

SCAN_LIMIT = 64 * 1024 * 1024
MARKER_GROUPS = {
    "rust_tauri_symbols": (b"tauri::", b"_ZN5tauri", b"tauri_runtime_wry"),
    "tauri_frontend_bridge": (b"__TAURI_INTERNALS__", b"__TAURI_INVOKE__"),
    "tauri_protocol": (b"tauri://localhost", b"tauri.localhost", b"tauri://"),
    "shell_plugin": (b"tauri_plugin_shell", b"plugin:shell|"),
    "updater_plugin": (b"tauri_plugin_updater", b"plugin:updater|"),
}
MACH_MAGICS = {bytes.fromhex(x) for x in ("feedface", "cefaedfe", "feedfacf", "cffaedfe",
                                         "cafebabe", "bebafeca", "cafebabf", "bfbafeca")}


def load_config(path):
    path = Path(path).expanduser().resolve(strict=True)
    if path.suffix.lower() == ".toml":
        try:
            import tomllib
        except ImportError as exc:
            raise ValueError("TOML inspection requires Python 3.11+; provide JSON or use the Tauri CLI.") from exc
        with path.open("rb") as f:
            data = tomllib.load(f)
    else:
        try:
            data = json.loads(path.read_text())
        except json.JSONDecodeError as exc:
            raise ValueError("Config is not strict JSON. JSON5 comments need the Tauri CLI or a JSON export: " + str(path)) from exc
    if not isinstance(data, dict):
        raise ValueError("Tauri config must be an object: " + str(path))
    return data


def config_summary(data):
    schema = re.search(r"config/(\d+)(?:$|/)", str(data.get("$schema", "")))
    if schema and schema.group(1) not in {"1", "2"}:
        raise ValueError("Unsupported Tauri config schema version: " + schema.group(1))
    version = 1 if isinstance(data.get("tauri"), dict) else 2
    core = data.get("tauri", {}) if version == 1 else data
    bundle = core.get("bundle", {})
    updater = core.get("updater", {}) if version == 1 else data.get("plugins", {}).get("updater", {})
    if not isinstance(bundle, dict) or not isinstance(updater, dict):
        raise ValueError("Invalid Tauri bundle/updater configuration structure")
    external = bundle.get("externalBin", []) or []
    if not isinstance(external, list) or any(not isinstance(x, str) for x in external):
        raise ValueError("bundle.externalBin must be an array of paths")
    return {"version": version,
            "identifier": bundle.get("identifier") if version == 1 else data.get("identifier"),
            "product_name": data.get("package", {}).get("productName") if version == 1 else data.get("productName"),
            "main_binary_name": data.get("mainBinaryName") if version == 2 else None,
            "external_bin": external, "resources_configured": bool(bundle.get("resources")),
            "updater_configured": bool(updater.get("active")) if version == 1 else bool(updater),
            "updater_artifacts": bundle.get("createUpdaterArtifacts") if version == 2 else None,
            "updater_endpoint_count": len(updater.get("endpoints", []) or []),
            "updater_public_key_present": bool(updater.get("pubkey"))}


def main_path(app, info):
    value = info.get("CFBundleExecutable")
    if isinstance(value, str) and value and Path(value).name == value:
        return app / "Contents/MacOS" / value
    directory = app / "Contents/MacOS"
    candidates = sorted(p for p in directory.iterdir() if p.is_file() and not p.is_symlink()
                        and os.access(p, os.X_OK)) if directory.is_dir() else []
    named = [p for p in candidates if p.name == app.stem]
    return named[0] if len(named) == 1 else (candidates[0] if len(candidates) == 1 else None)


def binary_evidence(path):
    found = set()
    if path is None or not path.is_file() or path.is_symlink():
        return {"groups": [], "bytes_scanned": 0, "truncated": False}
    scanned = 0
    tail = b""
    with path.open("rb") as f:
        while scanned < SCAN_LIMIT:
            chunk = f.read(min(1024 * 1024, SCAN_LIMIT - scanned))
            if not chunk:
                break
            scanned += len(chunk)
            block = tail + chunk
            for group, patterns in MARKER_GROUPS.items():
                if any(pattern in block for pattern in patterns):
                    found.add(group)
            tail = block[-128:]
    return {"groups": sorted(found), "bytes_scanned": scanned,
            "truncated": path.stat().st_size > scanned}


def inspect_tauri(app, info, config_path=None):
    app = Path(app)
    executable = main_path(app, info)
    evidence = binary_evidence(executable)
    config = None
    config_origin = None
    warnings = []
    if config_path is not None:
        config = config_summary(load_config(config_path))
        config_origin = "user-supplied source config"
    else:
        for filename in ("tauri.conf.json", "tauri.conf.json5", "Tauri.toml"):
            candidate = app / "Contents/Resources" / filename
            if candidate.is_file() and not candidate.is_symlink():
                try:
                    data = load_config(candidate)
                    schema = str(data.get("$schema", ""))
                    if "tauri.app" in schema or "tauri.studio" in schema or isinstance(data.get("tauri"), dict):
                        config = config_summary(data)
                        config_origin = "optional packaged config; not proof of compiled runtime config"
                        break
                except (ValueError, OSError) as exc:
                    warnings.append(str(exc))
    groups = evidence["groups"]
    detected = config is not None or "rust_tauri_symbols" in groups or len(groups) >= 2
    confidence = "high" if config is not None else ("medium" if detected else "unknown")
    macos = app / "Contents/MacOS"
    sidecars = []
    if macos.is_dir():
        for path in sorted(macos.iterdir()):
            if path != executable and path.is_file() and not path.is_symlink() and os.access(path, os.X_OK):
                sidecars.append({"path": str(path.relative_to(app)), "name": path.name,
                                 "classification": "sidecar candidate; verify declared externalBin or runtime use"})
    declared = [Path(x).name for x in config["external_bin"]] if config else []
    missing = [name for name in declared if not (macos / name).is_file()]
    warnings.append("Changing Info.plist does not rewrite compiled Tauri config, frontend assets, data-directory identity, capabilities, or updater endpoints.")
    if config is None:
        warnings.append("No source config available; externalBin declarations and runtime updater behavior remain unknown.")
    return {"detected": detected, "confidence": confidence, "binary_evidence": evidence,
            "config_origin": config_origin, "config": config,
            "sidecar_candidates": sidecars, "missing_declared_sidecars": missing,
            "resource_root": "Contents/Resources", "sidecar_root": "Contents/MacOS",
            "compiled_configuration": "not_modified", "runtime_updater": "configured" if config and config["updater_configured"] else "unknown",
            "warnings": warnings}


def digest(path):
    value = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def payload_snapshot(app, main_name):
    """Record resources and sibling executables; never follow directory symlinks."""
    entries = {}
    roots = [app / "Contents/Resources", app / "Contents/MacOS"]
    for base in roots:
        if not base.is_dir():
            continue
        for directory, dirs, files in os.walk(base, followlinks=False):
            directory = Path(directory)
            for filename in dirs + files:
                path = directory / filename
                rel = path.relative_to(app)
                if rel == Path("Contents/MacOS") / main_name:
                    continue
                if rel == Path("Contents/Resources/app-test-manifest.json") or "_CodeSignature" in rel.parts:
                    continue
                if path.is_symlink():
                    entries[str(rel)] = {"type": "symlink", "target": os.readlink(path)}
                elif path.is_file():
                    with path.open("rb") as f:
                        header = f.read(8)
                    macho = header[:4] in MACH_MAGICS
                    # CAFEBABE is also Java's class-file magic. A universal
                    # Mach-O header instead stores a small architecture count.
                    if header[:4] in {bytes.fromhex(x) for x in ("cafebabe", "bebafeca", "cafebabf", "bfbafeca")}:
                        order = "big" if header[:4] in {bytes.fromhex("cafebabe"), bytes.fromhex("cafebabf")} else "little"
                        macho = len(header) == 8 and 1 <= int.from_bytes(header[4:8], order) <= 32
                    entries[str(rel)] = {"type": "file", "sha256": digest(path), "macho": macho,
                                         "execute_bits": stat.S_IMODE(path.stat().st_mode) & 0o111}
            dirs[:] = [d for d in dirs if not (directory / d).is_symlink() and d != "_CodeSignature"]
    return entries


def verify_payload(app, snapshot, main_name, after_signing=False):
    current = payload_snapshot(app, main_name)
    if set(snapshot) != set(current):
        raise RuntimeError("Tauri payload paths changed: missing=" + repr(sorted(set(snapshot) - set(current)))
                           + "; extra=" + repr(sorted(set(current) - set(snapshot))))
    for rel, expected in snapshot.items():
        actual = current[rel]
        if expected["type"] == "symlink":
            if actual != expected:
                raise RuntimeError("Tauri payload symlink changed: " + rel)
        elif (actual.get("type") != "file" or actual.get("execute_bits") != expected["execute_bits"]
              or actual.get("macho") != expected["macho"]
              or ((not after_signing or not expected["macho"]) and actual.get("sha256") != expected["sha256"])):
            raise RuntimeError("Tauri sidecar/resource changed unexpectedly: " + rel)
    return {"paths_and_execute_bits": "passed", "entry_count": len(snapshot),
            "file_hashes": "passed except Mach-O signature changes" if after_signing else "passed",
            "runtime_sidecar_launch": "not_tested", "runtime_resource_access": "not_tested"}


def make_overlay(config, name, bundle_id):
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9-]*", name):
        raise ValueError("Use an ASCII test name with letters, digits and hyphens")
    if not re.fullmatch(r"[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+", bundle_id):
        raise ValueError("Invalid test bundle identifier")
    summary = config_summary(config)
    if summary["version"] == 1:
        return {"package": {"productName": name},
                "tauri": {"bundle": {"identifier": bundle_id}, "updater": {"active": False}}}
    return {"productName": name, "identifier": bundle_id, "mainBinaryName": name,
            "bundle": {"createUpdaterArtifacts": False}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path, help="Existing Tauri source config; not modified")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--name", default="LocalApp-Test")
    parser.add_argument("--bundle-id", default="local.apptest.copy")
    args = parser.parse_args()
    try:
        data = load_config(args.config)
        overlay = make_overlay(data, args.name, args.bundle_id)
        with args.output.expanduser().open("x") as f:
            json.dump(overlay, f, indent=2, ensure_ascii=False)
            f.write("\n")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print("Created source-build overlay: " + str(args.output.expanduser().resolve()))
    print("Apply with your project's Tauri CLI: tauri build --config <overlay> --bundles app")
    print("Sidecar/resource names and updater keys/endpoints were not rewritten.")
    if config_summary(data)["version"] == 2:
        print("v2: createUpdaterArtifacts=false does NOT disable the runtime updater plugin.")


if __name__ == "__main__":
    main()
