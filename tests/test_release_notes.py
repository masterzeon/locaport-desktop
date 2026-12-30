"""Release notes and asset checks without a GitHub connection."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.release_notes import highlights, render


class ReleaseNotesTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dist = Path(temp.name)
        self.tag = "v3.2.1"
        self.names = [
            "LocaPort-macos-arm64-v3.2.1.dmg",
            "LocaPort-macos-x64-v3.2.1.dmg",
            "LocaPort-macos-arm64-v3.2.1.app.zip",
            "LocaPort-macos-x64-v3.2.1.app.zip",
            "LocaPort-Windows-v3.2.1.exe",
            "LocaPort-ubuntu-v3.2.1.zip",
            "LocaPort-source-v3.2.1.zip",
            "SHA256SUMS.txt",
        ]
        for name in self.names:
            (self.dist / name).write_bytes(b"fixture")

    def test_exact_version_and_downloads(self):
        log = "## v3.2.1\n\n- New feature\n\n## v3.2.0\n\n- Old feature"
        notes = render(self.tag, highlights(self.tag, log), self.dist)
        self.assertTrue(notes.startswith("# LocaPort Desktop v3.2.1"))
        self.assertIn("New feature", notes)
        self.assertNotIn("Old feature", notes)
        self.assertIn("developer.apple.com/documentation/xcode/", notes)
        self.assertIn("FAQ.md#enable-developer-mode-on-iphone", notes)
        for name in self.names:
            self.assertEqual(notes.count(name), 1)

    @patch("tools.release_notes.subprocess.check_output")
    @patch("tools.release_notes.subprocess.run")
    def test_missing_entry_uses_commit_summaries(self, run, output):
        run.return_value.returncode = 0
        run.return_value.stdout = "v3.2.0\n"
        output.return_value = "- Improve discovery\n"
        self.assertEqual(highlights(self.tag, ""), "- Improve discovery")
        self.assertIn("v3.2.0..HEAD", output.call_args.args[0])

    def test_missing_empty_or_unexpected_assets_block_release(self):
        asset = self.dist / self.names[0]
        for action in ("missing", "empty", "unexpected"):
            with self.subTest(action=action):
                if action == "missing":
                    asset.unlink()
                elif action == "empty":
                    asset.touch()
                else:
                    asset.write_bytes(b"fixture")
                    (self.dist / "unknown.exe").write_bytes(b"fixture")
                with self.assertRaises(ValueError):
                    render(self.tag, "Update", self.dist)
