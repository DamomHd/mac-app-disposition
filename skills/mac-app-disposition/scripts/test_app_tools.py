#!/usr/bin/env python3
"""Run deterministic regressions; add --macos-smoke for real local signing tests."""
import argparse
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import app_test
import inspect_app


def fixture_bundle(path, name, executable=None, key=True):
    (path / "Contents").mkdir(parents=True)
    data = dict(CFBundleName=name, CFBundleIdentifier="local.fixture.original",
                CFBundlePackageType="APPL", CFBundleVersion="1")
    if executable:
        (path / "Contents/MacOS").mkdir()
        binary = path / "Contents/MacOS" / executable
        binary.write_bytes(b"preserved fixture binary")
        binary.chmod(0o755)
        if key:
            data["CFBundleExecutable"] = executable
    app_test.write_plist(path / "Contents/Info.plist", data)


class RegressionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_missing_helper_key_and_codeless_bundle(self):
        source = self.root / "Example.app"
        fixture_bundle(source, "Example", "Electron")
        for suffix in ("", " (GPU)"):
            name = "Example Helper" + suffix
            fixture_bundle(source / "Contents/Frameworks" / (name + ".app"), name, name,
                           key=suffix != " (GPU)")
        fixture_bundle(source / "Contents/Frameworks/Example Helper (Metadata).app", "Metadata")
        copy = self.root / "LocalApp-Test.app"
        shutil.copytree(source, copy)
        changes = app_test.rebrand(copy, "LocalApp-Test", "local.apptest.copy", "electron")
        self.assertEqual(sum(c.get("status") == "skipped" for c in changes), 1)
        helper = copy / "Contents/Frameworks/LocalApp-Test Helper (GPU).app"
        self.assertTrue((helper / "Contents/MacOS/LocalApp-Test Helper (GPU)").is_file())
        self.assertEqual((copy / "Contents/MacOS/LocalApp-Test").read_bytes(), b"preserved fixture binary")
        self.assertTrue((source / "Contents/MacOS/Electron").is_file())

    def test_ambiguous_executable_reports_path(self):
        app = self.root / "Example.app"
        fixture_bundle(app, "Example", "one", key=False)
        other = app / "Contents/MacOS/two"
        other.write_bytes(b"second"); other.chmod(0o755)
        with self.assertRaisesRegex(RuntimeError, "Info.plist.*Candidates: one, two"):
            app_test.resolve_executable(app)

    def test_generic_does_not_rename_unrelated_helpers(self):
        app = self.root / "Example.app"
        fixture_bundle(app, "Example", "Example")
        nested = app / "Contents/Frameworks/Example Helper.app"
        fixture_bundle(nested, "Example Helper", "Example Helper")
        app_test.rebrand(app, "LocalApp-Test", "local.apptest.copy", "generic-main-only")
        self.assertTrue((nested / "Contents/MacOS/Example Helper").is_file())

    def test_framework_detection(self):
        for dirname, expected in (("Electron Framework.framework", "electron"),
                                   ("QtCore.framework", "qt"), ("Python.framework", "python"),
                                   ("FlutterMacOS.framework", "flutter")):
            with self.subTest(framework=expected):
                app = self.root / (expected + ".app")
                fixture_bundle(app, expected, expected)
                (app / "Contents/Frameworks" / dirname).mkdir(parents=True)
                self.assertEqual(inspect_app.inventory(app)["framework"], expected)

    def test_receipt_and_extensions_block_automatic_mutation(self):
        app = self.root / "Example.app"
        fixture_bundle(app, "Example", "Example")
        receipt = app / "Contents/_MASReceipt/receipt"
        receipt.parent.mkdir(); receipt.write_bytes(b"receipt")
        (app / "Contents/Library/SystemExtensions/Example.systemextension").mkdir(parents=True)
        report = inspect_app.inventory(app)
        self.assertFalse(report["copy_test"]["automatic_eligible"])
        self.assertIn("Mac App Store receipt", report["copy_test"]["blockers"])

    def test_external_and_absolute_symlinks_block_copy_modifications(self):
        app = self.root / "Example.app"
        fixture_bundle(app, "Example", "Example")
        (app / "Contents/External").symlink_to("../../outside")
        (app / "Contents/Absolute").symlink_to(app / "Contents/MacOS")
        report = inspect_app.inventory(app)
        self.assertFalse(report["copy_test"]["automatic_eligible"])
        self.assertTrue(any("external symlink" in b for b in report["copy_test"]["blockers"]))
        self.assertTrue(any("absolute symlink" in b for b in report["copy_test"]["blockers"]))

    def test_log_classification_does_not_misidentify_sender(self):
        classify = inspect_app.classify_log
        self.assertEqual(classify("EXC_CRASH SIGABRT Namespace DYLD different Team IDs")["category"], "library_validation_failure")
        self.assertEqual(classify("EXC_CRASH SIGKILL")["category"], "sigkill_origin_unknown")
        self.assertEqual(classify("kill pid:123,name:Example.app")["category"], "external_termination_log")
        self.assertEqual(classify("Library not loaded: @rpath/Example")["category"], "dyld_failure")

    def test_permissions_are_preserved_and_exception_is_scoped(self):
        app = self.root / "Example.app"
        fixture_bundle(app, "Example", "Example")
        original = {"com.apple.security.cs.allow-jit": True}
        effective = app_test.signing_entitlements(app, original, True)
        self.assertTrue(effective[app_test.LIBRARY_VALIDATION_EXCEPTION])
        self.assertTrue(effective["com.apple.security.cs.allow-jit"])
        self.assertNotIn(app_test.LIBRARY_VALIDATION_EXCEPTION, original)
        self.assertEqual(app_test.signing_entitlements(app, original, True, False), original)
        self.assertEqual(app_test.signing_entitlements(app, original, False), original)

    def test_repair_refuses_original(self):
        app = self.root / "Example.app"
        fixture_bundle(app, "Example", "Example")
        with patch.object(app_test.sys, "platform", "darwin"), \
             patch.object(app_test.os, "geteuid", return_value=501), \
             patch.object(app_test.sys, "argv", ["app_test.py", str(app), "--repair-signature"]), \
             patch.object(app_test, "resign") as sign:
            with self.assertRaises(SystemExit) as error:
                app_test.main()
            self.assertEqual(error.exception.code, 2)
            sign.assert_not_called()


def run(args):
    result = subprocess.run([str(a) for a in args], capture_output=True)
    if result.returncode:
        raise RuntimeError(repr(args) + "\n" + result.stdout.decode(errors="replace")
                           + result.stderr.decode(errors="replace"))
    return result


def macos_smoke():
    if sys.platform != "darwin":
        raise RuntimeError("--macos-smoke requires macOS and Xcode Command Line Tools")
    run(["/usr/bin/xcrun", "--find", "clang"])
    for electron in (False, True):
        with tempfile.TemporaryDirectory(prefix="app-disposition-smoke-") as temp:
            root = Path(temp)
            app = root / "Original.app"
            fixture_bundle(app, "Original", "Original")
            framework_name = "Electron Framework" if electron else "TestFramework"
            framework = app / "Contents/Frameworks" / (framework_name + ".framework")
            version = framework / "Versions/A"
            (version / "Resources").mkdir(parents=True)
            (framework / "Versions/Current").symlink_to("A")
            (framework / framework_name).symlink_to("Versions/Current/" + framework_name)
            (framework / "Resources").symlink_to("Versions/Current/Resources")
            app_test.write_plist(version / "Resources/Info.plist", dict(
                CFBundleExecutable=framework_name, CFBundleIdentifier="local.fixture.framework",
                CFBundleName=framework_name, CFBundlePackageType="FMWK", CFBundleVersion="1"))
            lib_source = root / "library.c"
            lib_source.write_text("int fixture_value(void) { return 42; }\n")
            main_source = root / "main.c"
            main_source.write_text("extern int fixture_value(void); int main(void) { return fixture_value() == 42 ? 0 : 1; }\n")
            run(["/usr/bin/xcrun", "clang", "-dynamiclib", lib_source, "-install_name",
                 "@rpath/" + framework_name + ".framework/" + framework_name,
                 "-o", version / framework_name])
            run(["/usr/bin/xcrun", "clang", main_source, "-F", framework.parent,
                 "-framework", framework_name, "-Wl,-rpath,@executable_path/../Frameworks",
                 "-o", app / "Contents/MacOS/Original"])
            run(["/usr/bin/codesign", "--force", "--sign", "-", "--options", "runtime", framework])
            if not electron:
                sidecar_source = root / "sidecar.c"
                sidecar_source.write_text("int main(void) { return 0; }\n")
                sibling = app / "Contents/MacOS/z-sidecar"
                run(["/usr/bin/xcrun", "clang", sidecar_source, "-o", sibling])
                run(["/usr/bin/codesign", "--force", "--sign", "-", sibling])
            if electron:
                helper = framework.parent / "Original Helper (GPU).app"
                fixture_bundle(helper, "Original Helper (GPU)", "Original Helper (GPU)")
                run(["/usr/bin/xcrun", "clang", main_source, "-F", framework.parent,
                     "-framework", framework_name, "-Wl,-rpath,@executable_path/../../../../Frameworks",
                     "-o", helper / "Contents/MacOS/Original Helper (GPU)"])
                run(["/usr/bin/codesign", "--force", "--sign", "-", "--options", "runtime", helper])
            jit_entitlements = root / "original-entitlements.plist"
            app_test.write_plist(jit_entitlements, {"com.apple.security.cs.allow-jit": True})
            run(["/usr/bin/codesign", "--force", "--sign", "-", "--options", "runtime",
                 "--entitlements", jit_entitlements, app])
            original_info = (app / "Contents/Info.plist").read_bytes()
            destination = root / "FixtureTest.app"
            output = run([sys.executable, Path(__file__).with_name("app_test.py"), app,
                          "--name", "FixtureTest", "--bundle-id", "local.fixture.copy",
                          "--destination", destination])
            run([destination / "Contents/MacOS/FixtureTest"])
            if electron:
                run([destination / "Contents/Frameworks/FixtureTest Helper (GPU).app/Contents/MacOS/FixtureTest Helper (GPU)"])
            assert (app / "Contents/Info.plist").read_bytes() == original_info
            assert app_test.read_entitlements(destination)[app_test.LIBRARY_VALIDATION_EXCEPTION] is True
            assert app_test.read_entitlements(destination)["com.apple.security.cs.allow-jit"] is True
            run([sys.executable, Path(__file__).with_name("app_test.py"), destination,
                 "--name", "FixtureTest", "--bundle-id", "local.fixture.copy", "--repair-signature"])
            run([destination / "Contents/MacOS/FixtureTest"])
            print("PASS real macOS smoke:", "electron-shaped package + Helper" if electron else "generic native package")
    print("Smoke scope: real compiled fixtures, not a production Electron runtime or all third-party apps.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--macos-smoke", action="store_true")
    args = parser.parse_args()
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(RegressionTests))
    if not result.wasSuccessful():
        sys.exit(1)
    if args.macos_smoke:
        macos_smoke()
