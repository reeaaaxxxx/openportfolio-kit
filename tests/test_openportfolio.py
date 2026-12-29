import csv
import json
import tempfile
import unittest
from pathlib import Path
from openportfolio import category, run, scan, safe_csv, main

class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.root = self.base / "source"
        self.root.mkdir()
        self.out = self.base / "output"

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, path, data=b"example"):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return target

    def test_classification(self):
        self.assertEqual(category(".ai"), "Design source")
        self.assertEqual(category(".woff2"), "Support")
        self.assertEqual(category(".xyz"), "Other")

    def test_scan_groups_and_ignores(self):
        self.put("Packaging/Final.PDF")
        self.put("Notes.txt")
        self.put(".git/secret.txt")
        entries, warnings = scan(self.root)
        self.assertEqual({r["project"] for r in entries}, {"Packaging", "(root)"})
        self.assertFalse(warnings)

    def test_generate_preserves_source_and_duplicates(self):
        first = self.put("A/one.psd", b"123")
        second = self.put("B/two.psd", b"123")
        self.put("B/three.psd", b"abc")
        self.assertEqual(run(self.root, self.out, True), (3, 0))
        data = json.loads((self.out / "inventory.json").read_text())
        self.assertEqual([r["duplicate_group"] for r in data["files"]], ["D0001", "", "D0001"])
        self.assertEqual(first.read_bytes(), second.read_bytes())
        with (self.out/"inventory.csv").open(encoding="utf-8-sig") as file:
            self.assertEqual(len(list(csv.DictReader(file))), 3)
        self.assertTrue((self.out/"case-study-template.md").exists())

    def test_no_overwrite_or_inside_source(self):
        with self.assertRaises(ValueError):
            run(self.root, self.root/"inside")
        self.out.mkdir()
        with self.assertRaises(FileExistsError):
            run(self.root, self.out)

    def test_html_escapes_filename(self):
        self.put("project/amp&text.txt")
        run(self.root, self.out)
        report = (self.out/"report.html").read_text()
        self.assertIn("amp&amp;text.txt",report)
        self.assertNotIn("amp&text.txt",report)
        self.assertNotIn(str(self.root), report)

    def test_csv_formula_guard(self):
        self.assertEqual(safe_csv("=1+1"), "'=1+1")
        self.assertEqual(safe_csv("  @SUM(1)"), "'  @SUM(1)")
        self.assertEqual(safe_csv("plain"), "plain")

    def test_symlinks_skipped(self):
        outside=self.base/"outside"
        outside.mkdir()
        (outside/"private.txt").write_text("secret")
        try:
            (self.root/"link").symlink_to(outside, target_is_directory=True)
            (self.root/"filelink.txt").symlink_to(outside/"private.txt")
        except OSError:
            self.skipTest("symlinks unavailable")
        records, _ = scan(self.root)
        self.assertEqual(records, [])

    def test_empty_input(self):
        self.assertEqual(run(self.root, self.out), (0,0))
        self.assertEqual(json.loads((self.out/"inventory.json").read_text())["file_count"],0)
    
    def test_cli_error(self):
        self.assertEqual(main([str(self.root), "--out", str(self.root/"bad")]),1)

    def test_previews_opt_in(self):
        import base64
        data=base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jR5sAAAAASUVORK5CYII=")
        self.put("A/pixel.png", data)
        run(self.root,self.out)
        self.assertNotIn("src=\"data:image/png", (self.out/"report.html").read_text())
        run(self.root,self.base/"preview",previews=True)
        self.assertIn("src=\"data:image/png", (self.base/"preview"/"report.html").read_text())

if __name__ == "__main__":
    unittest.main()
