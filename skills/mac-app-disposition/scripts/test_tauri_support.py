#!/usr/bin/env python3
"""Tauri-specific regressions; no external packages, network or GUI required."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import app_test
import inspect_app
import tauri_support as tauri
from test_app_tools import fixture_bundle


class TauriTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.app = self.root / "Original.app"
        fixture_bundle(self.app, "Original", "Original")
        self.resources = self.app / "Contents/Resources"
        self.resources.mkdir()
        (self.resources / "original-name.txt").write_text("retain resource name and data")
        self.sidecar = self.app / "Contents/MacOS/original-sidecar"
        self.sidecar.write_text("#!/bin/sh\nexit 0\n")
        self.sidecar.chmod(0o755)
        self.info = app_test.read_plist(self.app / "Contents/Info.plist")

    def tearDown(self):
        self.temp.cleanup()

    def write_config(self, data):
        path = self.root / "tauri.conf.json"
        path.write_text(json.dumps(data))
        return path

    def test_marker_detection_selects_tauri_adapter(self):
        (self.app / "Contents/MacOS/Original").write_bytes(b"tauri::Manager\0__TAURI_INTERNALS__\0")
        report = inspect_app.inventory(self.app)
        self.assertEqual(report["framework"], "tauri")
        self.assertEqual(report["copy_test"]["adapter"], "tauri")
        self.assertEqual(report["tauri"]["confidence"], "medium")

    def test_webkit_alone_is_not_a_tauri_fingerprint(self):
        (self.app / "Contents/MacOS/Original").write_bytes(b"WebKit.framework\0WKWebView\0")
        self.assertFalse(tauri.inspect_tauri(self.app, self.info)["detected"])

    def test_user_v2_config_audits_sidecars_and_updater(self):
        config = self.write_config({"identifier": "local.fixture.original", "productName": "Original",
                                    "bundle": {"externalBin": ["binaries/original-sidecar"], "resources": ["data/*"]},
                                    "plugins": {"updater": {"pubkey": "public", "endpoints": ["https://example.invalid"]}}})
        report = tauri.inspect_tauri(self.app, self.info, config)
        self.assertTrue(report["detected"])
        self.assertEqual(report["config"]["version"], 2)
        self.assertEqual(report["missing_declared_sidecars"], [])
        self.assertEqual(report["runtime_updater"], "configured")
        self.assertEqual(report["compiled_configuration"], "not_modified")

    def test_missing_sidecar_is_reported(self):
        config = self.write_config({"identifier": "local.fixture.original", "bundle": {"externalBin": ["bin/missing"]}})
        self.assertEqual(tauri.inspect_tauri(self.app, self.info, config)["missing_declared_sidecars"], ["missing"])

    def test_package_adaptation_preserves_sidecars_and_resources(self):
        before = tauri.payload_snapshot(self.app, "Original")
        app_test.rebrand(self.app, "LocalApp-Test", "local.apptest.copy", "tauri")
        self.assertTrue(self.sidecar.is_file())
        self.assertTrue((self.resources / "original-name.txt").is_file())
        result = tauri.verify_payload(self.app, before, "LocalApp-Test")
        self.assertEqual(result["file_hashes"], "passed")

    def test_payload_content_mutation_fails(self):
        before = tauri.payload_snapshot(self.app, "Original")
        (self.resources / "original-name.txt").write_text("changed")
        with self.assertRaisesRegex(RuntimeError, "changed unexpectedly"):
            tauri.verify_payload(self.app, before, "Original")

    def test_sidecar_rename_and_permission_change_fail(self):
        before = tauri.payload_snapshot(self.app, "Original")
        self.sidecar.chmod(0o644)
        with self.assertRaisesRegex(RuntimeError, "changed unexpectedly"):
            tauri.verify_payload(self.app, before, "Original")
        self.sidecar.chmod(0o755)
        self.sidecar.rename(self.sidecar.with_name("other"))
        with self.assertRaisesRegex(RuntimeError, "payload paths changed"):
            tauri.verify_payload(self.app, before, "Original")

    def test_macho_signature_mutation_only_allowed_after_signing(self):
        self.sidecar.write_bytes(bytes.fromhex("cffaedfe") + b"fake-code-and-signature")
        before = tauri.payload_snapshot(self.app, "Original")
        self.sidecar.write_bytes(self.sidecar.read_bytes() + b"new-signature")
        with self.assertRaises(RuntimeError):
            tauri.verify_payload(self.app, before, "Original")
        self.assertEqual(tauri.verify_payload(self.app, before, "Original", True)["paths_and_execute_bits"], "passed")

    def test_v1_overlay_and_source_preservation(self):
        config = {"package": {"productName": "Original"}, "tauri": {
            "bundle": {"identifier": "local.fixture.original", "externalBin": ["binaries/original-sidecar"]},
            "updater": {"active": True, "pubkey": "public"}}}
        original = copy.deepcopy(config)
        overlay = tauri.make_overlay(config, "LocalApp-Test", "local.apptest.copy")
        self.assertEqual(overlay["package"]["productName"], "LocalApp-Test")
        self.assertEqual(overlay["tauri"]["bundle"]["identifier"], "local.apptest.copy")
        self.assertFalse(overlay["tauri"]["updater"]["active"])
        self.assertNotIn("mainBinaryName", overlay)
        self.assertEqual(config, original)

    def test_java_class_resource_is_not_exempted_as_macho(self):
        java = self.resources / "Example.class"
        java.write_bytes(bytes.fromhex("cafebabe00000034") + b"java-bytecode")
        snapshot = tauri.payload_snapshot(self.app, "Original")
        self.assertFalse(snapshot["Contents/Resources/Example.class"]["macho"])
        java.write_bytes(java.read_bytes() + b"changed")
        with self.assertRaises(RuntimeError):
            tauri.verify_payload(self.app, snapshot, "Original", after_signing=True)

    def test_v2_overlay_keeps_updater_keys_and_runtime_configuration(self):
        config = {"identifier": "local.fixture.original", "productName": "Original",
                  "plugins": {"updater": {"pubkey": "public", "endpoints": ["https://example.invalid"]}},
                  "bundle": {"externalBin": ["binaries/original-sidecar"]}}
        original = copy.deepcopy(config)
        overlay = tauri.make_overlay(config, "LocalApp-Test", "local.apptest.copy")
        self.assertEqual(overlay["mainBinaryName"], "LocalApp-Test")
        self.assertFalse(overlay["bundle"]["createUpdaterArtifacts"])
        self.assertNotIn("plugins", overlay)
        self.assertNotIn("externalBin", overlay["bundle"])
        self.assertEqual(config, original)

    def test_missing_sidecar_blocks_copy_before_mutation(self):
        config = self.write_config({"identifier": "local.fixture.original", "bundle": {"externalBin": ["missing"]}})
        with patch.object(app_test.sys, "platform", "darwin"), \
             patch.object(app_test.os, "geteuid", return_value=501), \
             patch.object(app_test.sys, "argv", ["app_test.py", str(self.app), "--adapter", "tauri", "--tauri-config", str(config)]), \
             patch.object(app_test, "run") as mutation:
            with self.assertRaises(SystemExit) as error:
                app_test.main()
            self.assertEqual(error.exception.code, 2)
            mutation.assert_not_called()

    def test_unknown_schema_is_not_silently_treated_as_v2(self):
        with self.assertRaisesRegex(ValueError, "Unsupported Tauri"):
            tauri.make_overlay({"$schema": "https://schema.tauri.app/config/3"}, "LocalApp-Test", "local.apptest.copy")


if __name__ == "__main__":
    unittest.main(verbosity=2)
