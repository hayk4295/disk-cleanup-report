import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from disk_cleanup_report import scan

CLI = Path(__file__).resolve().parent / "disk_cleanup_report.py"


class DiskCleanupTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def write(self, relative, data=b"abc", timestamp=100):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        os.utime(path, (timestamp, timestamp))
        return path

    def test_rank_limit_and_match_total(self):
        self.write("small")
        self.write("nested/medium", b"abcde")
        self.write("large", b"abcdefgh")
        report = scan(self.root, 4, 0, 1)
        self.assertEqual(report["scanned"], 3)
        self.assertEqual(report["matched"], 2)
        self.assertEqual(report["matched_logical_bytes"], 13)
        self.assertEqual(report["files"][0]["path"], "large")

    def test_age_cutoff(self):
        self.write("old", timestamp=100)
        self.write("new", timestamp=101)
        report = scan(self.root, 0, 1, 5, now=86500)
        self.assertEqual([row["path"] for row in report["files"]], ["old"])

    def test_does_not_follow_directory_links(self):
        with tempfile.TemporaryDirectory() as outside:
            dest = Path(outside)
            (dest / "not-in-inventory").write_bytes(b"secret")
            try:
                (self.root / "outside").symlink_to(dest, target_is_directory=True)
            except (NotImplementedError, OSError):
                self.skipTest("symlink creation unavailable")
            report = scan(self.root, 0, 0, 8)
        self.assertEqual(report["skipped_symlinks"], 1)
        self.assertEqual(report["scanned"], 0)

    def test_cli_json_does_not_modify_input(self):
        file = self.write("spaces and ünicode.txt", b"test")
        before = file.stat().st_mtime_ns
        result = subprocess.run(
            [sys.executable, str(CLI), str(self.root), "--min-mib", "0", "--json"],
            text=True, capture_output=True, check=True,
        )
        report = json.loads(result.stdout)
        self.assertEqual(report["mode"], "preview")
        self.assertEqual(report["files"][0]["path"], file.name)
        self.assertEqual(file.read_bytes(), b"test")
        self.assertEqual(file.stat().st_mtime_ns, before)

    def test_cli_invalid_path_and_limit(self):
        missing = subprocess.run([sys.executable, str(CLI), str(self.root / "missing")],
                                 capture_output=True)
        invalid = subprocess.run([sys.executable, str(CLI), str(self.root), "--limit", "0"],
                                 capture_output=True)
        self.assertEqual(missing.returncode, 2)
        self.assertEqual(invalid.returncode, 2)


if __name__ == "__main__":
    unittest.main()
