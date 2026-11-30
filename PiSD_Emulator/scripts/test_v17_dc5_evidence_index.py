"""Focused validation tests for the source-bound V17 DC5 evidence index."""

import hashlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from PIL import Image

from v17_dc5_evidence_index import REPORTS, _verify_reported_hashes, build_evidence_index


class EvidenceIndexTest(unittest.TestCase):
    def make_bundle(self, root: Path, revision: str = "candidate-sha") -> None:
        image_path = root / "sample.png"
        Image.new("RGB", (12, 8), "white").save(image_path)
        image_sha = hashlib.sha256(image_path.read_bytes()).hexdigest()
        zip_path = root / "sample.zip"
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_STORED) as archive:
            archive.writestr("manifest.json", "{}")
        zip_sha = hashlib.sha256(zip_path.read_bytes()).hexdigest()

        for name in REPORTS:
            report = {"revision": revision, "hardware_enabled": False, "page_errors": []}
            if name == REPORTS[0]:
                report.pop("hardware_enabled")  # runtime guard remains in the caller.
                report["scope"] = "virtual hardware only; no motor authorization"
            if name == "v17-m01-shell.json":
                report["evidence"] = [
                    {"file": image_path.name, "sha256": image_sha},
                    {"file": zip_path.name, "sha256": zip_sha},
                ]
            (root / name).write_text(json.dumps(report), encoding="utf-8")

    def test_indexes_verified_artifacts_without_claiming_acceptance(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.make_bundle(root)
            index = build_evidence_index(root, "candidate-sha")
        self.assertEqual(index["report_count"], len(REPORTS))
        self.assertEqual(index["screenshot_count"], 1)
        self.assertEqual(index["screenshots"][0]["dimensions"], [12, 8])
        self.assertEqual(index["zip_archives"][0]["member_count"], 1)
        self.assertEqual(index["zip_archives"][0]["members"], ["manifest.json"])
        self.assertEqual(index["zip_archives"][0]["zip_crc"], "PASS")
        self.assertEqual(set(index["decisions"]), {f"D{i:02}" for i in range(1, 11)})
        self.assertTrue(all(row["design_acceptance"] == "OPEN" for row in index["decisions"].values()))
        self.assertTrue(all(row["owner_acceptance"] == "OPEN" for row in index["decisions"].values()))
        self.assertEqual(index["decisions"]["D05"]["automated_evidence"], "PARTIAL")
        self.assertNotIn("v17-m02-authority.json", index["decisions"]["D05"]["reports"])
        self.assertIn("v17-m02-browser-authority.json", index["decisions"]["D05"]["required_external_artifacts"])

    def test_rejects_revision_mismatch(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.make_bundle(root)
            report = json.loads((root / REPORTS[0]).read_text())
            report["revision"] = "other-sha"
            (root / REPORTS[0]).write_text(json.dumps(report))
            with self.assertRaisesRegex(AssertionError, "does not match"):
                build_evidence_index(root, "candidate-sha")

    def test_rejects_hardware_enabled_capture(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.make_bundle(root)
            with self.assertRaisesRegex(AssertionError, "hardware-disabled"):
                build_evidence_index(root, "candidate-sha", hardware_enabled=True)

    def test_rejects_reported_hash_mismatch(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.make_bundle(root)
            report = json.loads((root / "v17-m01-shell.json").read_text())
            report["evidence"][0]["sha256"] = "0" * 64
            (root / "v17-m01-shell.json").write_text(json.dumps(report))
            with self.assertRaisesRegex(AssertionError, "SHA-256 mismatch"):
                build_evidence_index(root, "candidate-sha")

    def test_rejects_generic_screenshot_mapping_hash_mismatch(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            Image.new("RGB", (12, 8), "white").save(root / "sample.png")
            report = {"screenshots": {"sample.png": "0" * 64}}
            with self.assertRaisesRegex(AssertionError, "SHA-256 mismatch"):
                _verify_reported_hashes("separate AI/replay report", report, root)

    def test_rejects_non_png_content_with_png_extension(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.make_bundle(root)
            Image.new("RGB", (12, 8), "white").save(root / "renamed.jpg.png", format="JPEG")
            with self.assertRaisesRegex(AssertionError, "is not a PNG"):
                build_evidence_index(root, "candidate-sha")

    def test_rejects_zip_crc_failure(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.make_bundle(root)
            archive_path = root / "sample.zip"
            data = archive_path.read_bytes()
            offset = data.index(b"{}")
            archive_path.write_bytes(data[:offset] + b"XX" + data[offset + 2:])
            with self.assertRaisesRegex(AssertionError, "Corrupt ZIP member"):
                build_evidence_index(root, "candidate-sha")

    def test_requires_hardware_flag_except_for_scoped_m0_report(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.make_bundle(root)
            report = json.loads((root / "v17-m01-shell.json").read_text())
            report.pop("hardware_enabled")
            (root / "v17-m01-shell.json").write_text(json.dumps(report))
            with self.assertRaisesRegex(AssertionError, "missing hardware_enabled"):
                build_evidence_index(root, "candidate-sha")

    def test_m0_missing_flag_requires_virtual_only_scope(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.make_bundle(root)
            report = json.loads((root / REPORTS[0]).read_text())
            report.pop("scope")
            (root / REPORTS[0]).write_text(json.dumps(report))
            with self.assertRaisesRegex(AssertionError, "missing its virtual-only scope"):
                build_evidence_index(root, "candidate-sha")


if __name__ == "__main__":
    unittest.main(verbosity=2)
