import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from snapshot_store import get_snapshot, save_snapshot
from validate_snapshot import M2_IMAGE_PIN, compatibility_profile, snapshot_id, validate_snapshot

FIXTURES = Path(__file__).parent / "fixtures"


class SnapshotContractTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / "source"
        self.store = self.root / "store"
        shutil.copytree(FIXTURES / "valid", self.source)
        self.manifest_path = self.source / "manifest.json"
        self.manifest = validate_snapshot(self.source)
        self.profile = compatibility_profile(self.manifest)

    def rewrite(self):
        self.manifest_path.write_text(json.dumps(self.manifest))

    def test_compatibility_requires_an_external_profile(self):
        with self.assertRaisesRegex(ValueError, "external expected profile"):
            validate_snapshot(self.source, mode="compatible")
        for name, different in (
            ("python_version", "3.13.1"), ("pytest_version", "9.1.0"),
            ("coverage_version", "8.1.0"), ("pytest_cov_version", None),
            ("docker", {"image": "test-fixture:1", "digest": "sha256:" + "3" * 64}),
        ):
            with self.subTest(field=name):
                profile = {**self.profile, "environment": {**self.profile["environment"], name: different}}
                with self.assertRaisesRegex(ValueError, "Compatibility mismatch"):
                    validate_snapshot(self.source, mode="compatible", expected_profile=profile)

    def test_strict_requires_approval_and_cli_rejects_incompatible(self):
        self.profile["approved_snapshot_ids"] = [snapshot_id(self.manifest)]
        with self.assertRaisesRegex(ValueError, "pinned M2 Docker image"):
            validate_snapshot(self.source, mode="strict", expected_profile=self.profile)
        self.manifest["environment"]["docker"]["digest"] = M2_IMAGE_PIN.read_text().strip()
        self.rewrite()
        self.profile = compatibility_profile(self.manifest)
        with self.assertRaisesRegex(ValueError, "approval list"):
            validate_snapshot(self.source, mode="strict", expected_profile=self.profile)
        self.profile["approved_snapshot_ids"] = [snapshot_id(self.manifest)]
        validate_snapshot(self.source, mode="canonical", expected_profile=self.profile)
        self.profile["configuration"] = {**self.profile["configuration"], "worker_count": 2}
        profile_file = self.root / "expected.json"
        profile_file.write_text(json.dumps(self.profile))
        result = subprocess.run(
            [sys.executable, str(FIXTURES.parent.parent / "validate_snapshot.py"), str(self.source),
             "--mode", "strict", "--expected-profile", str(profile_file)],
            text=True, capture_output=True,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("Compatibility mismatch: configuration", result.stderr)

    def test_invalid_sample_rejected_before_storage(self):
        shutil.copyfile(FIXTURES / "invalid" / "misspelled-artifact.json", self.manifest_path)
        with self.assertRaisesRegex(ValueError, "coverage_matrix"):
            save_snapshot(self.source, self.store)
        self.assertFalse(self.store.exists())

    def test_unsupported_version_and_invalid_calendar_date(self):
        self.manifest["schema_version"] = 1
        self.rewrite()
        with self.assertRaisesRegex(ValueError, "Unsupported"):
            validate_snapshot(self.source)
        self.manifest["schema_version"] = 2
        self.manifest["collected_at"] = "2026-02-30T18:00:00Z"
        self.rewrite()
        with self.assertRaisesRegex(ValueError, "date-time"):
            validate_snapshot(self.source)

    def test_size_checksum_missing_and_traversal(self):
        relative = self.manifest["artifacts"]["test_inventory"]["path"]
        path = self.source / relative
        original = path.read_bytes()
        path.write_bytes(b"")
        with self.assertRaisesRegex(ValueError, "Size mismatch"):
            save_snapshot(self.source, self.store)
        path.write_bytes(b"x" * len(original))
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            save_snapshot(self.source, self.store)
        path.unlink()
        with self.assertRaises(FileNotFoundError):
            save_snapshot(self.source, self.store)
        path.symlink_to(FIXTURES.resolve() / "valid" / relative)
        with self.assertRaisesRegex(ValueError, "Symbolic link"):
            save_snapshot(self.source, self.store)
        self.manifest["artifacts"]["test_inventory"]["path"] = "sub/../tests.txt"
        self.rewrite()
        with self.assertRaisesRegex(ValueError, "does not match"):
            save_snapshot(self.source, self.store)
        self.assertFalse(self.store.exists())

    def test_owner_and_configuration_are_part_of_identity(self):
        first = save_snapshot(self.source, self.store)
        with self.assertRaises(FileExistsError):
            save_snapshot(self.source, self.store)
        self.manifest["configuration"]["test_phase"] = "full"
        self.rewrite()
        second = save_snapshot(self.source, self.store)
        self.assertEqual(second.parent, first.parent)
        self.assertNotEqual(second, first)
        self.manifest["repository"] = "another/project"
        self.rewrite()
        third = save_snapshot(self.source, self.store)
        self.assertNotEqual(third.parents[2], first.parents[2])
        with self.assertRaisesRegex(ValueError, "Compatibility mismatch"):
            get_snapshot("example/project", "1" * 40, self.store, second.name,
                         expected_profile=self.profile)
        directory, _ = get_snapshot("example/project", "1" * 40, self.store, first.name,
                                    expected_profile=self.profile)
        self.assertEqual(directory, first)

    def test_concurrent_saves_publish_one_snapshot(self):
        def attempt(_):
            try:
                return save_snapshot(self.source, self.store)
            except FileExistsError:
                return None

        with ThreadPoolExecutor(max_workers=2) as workers:
            outcomes = list(workers.map(attempt, range(2)))
        paths = [path for path in outcomes if path is not None]
        self.assertEqual(len(paths), 1)
        self.assertEqual(list(paths[0].parent.iterdir()), paths)
        validate_snapshot(paths[0])


if __name__ == "__main__":
    unittest.main()
