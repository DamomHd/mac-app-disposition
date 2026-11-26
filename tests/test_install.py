import importlib.util
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("install_skill", ROOT / "scripts/install_skill.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.destination = Path(self.temp.name) / "skills/mac-app-disposition"
        self.source = ROOT / "skills/mac-app-disposition"

    def tearDown(self):
        self.temp.cleanup()

    def test_install_and_backup_update(self):
        module.install(self.source, self.destination)
        marker = self.destination / "old-local-file.txt"
        marker.write_text("retain in backup")
        module.install(self.source, self.destination, update=True)
        self.assertFalse(marker.exists())
        backups = list(self.destination.parent.glob("mac-app-disposition.backup-*"))
        self.assertEqual(len(backups), 1)
        self.assertEqual((backups[0] / marker.name).read_text(), "retain in backup")
        self.assertTrue((self.destination / "scripts/tauri_support.py").is_file())

    def test_existing_destination_is_not_silently_overwritten(self):
        module.install(self.source, self.destination)
        with self.assertRaises(FileExistsError):
            module.install(self.source, self.destination)

    def test_dry_run_does_not_create_directories(self):
        module.install(self.source, self.destination, dry_run=True)
        self.assertFalse(self.destination.parent.exists())


if __name__ == "__main__":
    unittest.main()
