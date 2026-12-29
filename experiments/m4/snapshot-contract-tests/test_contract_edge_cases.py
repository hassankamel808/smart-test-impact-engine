"""Edge cases asked for in leader review 1, section 4.3: approval claims, symlinks at every level,
artifact paths, and a file changing while the store copies it."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import snapshot_store
from snapshot_store import build_snapshot_path, get_snapshot, save_snapshot
from validate_snapshot import M2_IMAGE_PIN, compatibility_profile, snapshot_id, validate_snapshot

FIXTURES = Path(__file__).parent / "fixtures"


class SnapshotEdgeCaseTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / "source"
        self.store = self.root / "store"
        shutil.copytree(FIXTURES / "valid", self.source)
        self.manifest_path = self.source / "manifest.json"
        self.manifest = validate_snapshot(self.source)

    def rewrite(self):
        self.manifest_path.write_text(json.dumps(self.manifest))

    def pinned_profile(self):
        self.manifest["environment"]["docker"]["digest"] = M2_IMAGE_PIN.read_text().strip()
        self.rewrite()
        return compatibility_profile(validate_snapshot(self.source))

    # ---------------------------------------------------------------- approval
    def test_manifest_cannot_carry_its_own_approval(self):
        self.manifest["approved_snapshot_ids"] = [snapshot_id(self.manifest)]
        self.rewrite()
        with self.assertRaisesRegex(ValueError, "approved_snapshot_ids|Additional properties"):
            validate_snapshot(self.source)

    def test_strict_needs_the_id_in_the_callers_profile(self):
        profile = self.pinned_profile()
        for approved in (None, [], ["0" * 64]):
            with self.subTest(approved=approved):
                if approved is not None:
                    profile["approved_snapshot_ids"] = approved
                with self.assertRaisesRegex(ValueError, "approval list"):
                    validate_snapshot(self.source, mode="strict", expected_profile=profile)
        profile["approved_snapshot_ids"] = [snapshot_id(validate_snapshot(self.source))]
        validate_snapshot(self.source, mode="strict", expected_profile=profile)

    def test_profile_copied_from_another_commit_is_rejected(self):
        profile = self.pinned_profile()
        profile["approved_snapshot_ids"] = [snapshot_id(validate_snapshot(self.source))]
        profile["commit_sha"] = "2" * 40
        with self.assertRaisesRegex(ValueError, "Compatibility mismatch"):
            validate_snapshot(self.source, mode="strict", expected_profile=profile)

    # ---------------------------------------------------------------- symlinks
    def test_artifact_inside_symlinked_subdirectory_is_rejected(self):
        relative = self.manifest["artifacts"]["test_inventory"]["path"]
        real = self.root / "elsewhere"
        real.mkdir()
        shutil.copyfile(self.source / relative, real / "inventory.txt")
        (self.source / "linked").symlink_to(real, target_is_directory=True)
        self.manifest["artifacts"]["test_inventory"]["path"] = "linked/inventory.txt"
        self.rewrite()
        with self.assertRaisesRegex(ValueError, "Symbolic link"):
            validate_snapshot(self.source)

    def test_manifest_symlink_is_rejected(self):
        real = self.root / "manifest-real.json"
        shutil.move(self.manifest_path, real)
        self.manifest_path.symlink_to(real)
        with self.assertRaisesRegex(ValueError, "Symbolic link"):
            validate_snapshot(self.source)

    def test_symlinked_snapshot_root_is_validated_at_its_target(self):
        """The caller names the root, so a link to it is resolved once; every artifact below must
        still be a regular file inside the resolved target. The store records the resolved copy."""
        link = self.root / "link-to-source"
        link.symlink_to(self.source, target_is_directory=True)
        self.assertEqual(snapshot_id(validate_snapshot(link)), snapshot_id(self.manifest))
        published = save_snapshot(link, self.store)
        self.assertFalse(published.is_symlink())

    def test_symlink_inside_store_path_is_rejected(self):
        identifier = snapshot_id(self.manifest)
        owner, repository = self.manifest["repository"].split("/")
        (self.store / owner).mkdir(parents=True)
        outside = self.root / "outside"
        outside.mkdir()
        (self.store / owner / repository).symlink_to(outside, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "Symbolic link in store path"):
            build_snapshot_path(self.store, self.manifest["repository"], self.manifest["commit_sha"], identifier)
        with self.assertRaisesRegex(ValueError, "Symbolic link in store path"):
            save_snapshot(self.source, self.store)
        self.assertEqual(list(outside.iterdir()), [])

    # ---------------------------------------------------------------- artifact paths
    def test_artifact_path_forms_are_rejected(self):
        for bad in ("/etc/passwd", "../outside.txt", "a/./b.txt", "a//b.txt", "a\\b.txt", "", "a/b.txt\n"):
            with self.subTest(path=bad):
                self.manifest["artifacts"]["test_inventory"]["path"] = bad
                self.rewrite()
                with self.assertRaisesRegex(ValueError, "does not match|Path escapes|is too short"):
                    validate_snapshot(self.source)

    def test_artifact_path_naming_a_directory_is_rejected(self):
        (self.source / "folder").mkdir()
        self.manifest["artifacts"]["test_inventory"]["path"] = "folder"
        self.rewrite()
        with self.assertRaisesRegex(ValueError, "regular file"):
            validate_snapshot(self.source)

    def test_two_artifacts_cannot_share_one_file(self):
        names = list(self.manifest["artifacts"])
        first, second = self.manifest["artifacts"][names[0]], self.manifest["artifacts"][names[1]]
        second.update({key: first[key] for key in ("path", "size_bytes", "sha256")})
        self.rewrite()
        with self.assertRaisesRegex(ValueError, "Repeated artifact file"):
            validate_snapshot(self.source)

    # ---------------------------------------------------------------- races
    def test_file_changed_during_copy_publishes_nothing(self):
        relative = self.manifest["artifacts"]["test_inventory"]["path"]
        real_copy = shutil.copyfile

        def tampering_copy(source, target, *args, **kwargs):
            result = real_copy(source, target, *args, **kwargs)
            if str(target).endswith(relative):
                Path(target).write_bytes(b"tampered" + Path(target).read_bytes()[8:])
            return result

        with mock.patch.object(snapshot_store.shutil, "copyfile", side_effect=tampering_copy):
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch|changed while being copied"):
                save_snapshot(self.source, self.store)
        commit_dir = self.store.joinpath(*self.manifest["repository"].split("/"), self.manifest["commit_sha"])
        self.assertEqual([p.name for p in commit_dir.iterdir()] if commit_dir.exists() else [], [])

    def test_retrieval_detects_a_store_edited_after_publication(self):
        published = save_snapshot(self.source, self.store)
        relative = self.manifest["artifacts"]["test_inventory"]["path"]
        target = published / relative
        target.write_bytes(b"x" * target.stat().st_size)
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            get_snapshot(self.manifest["repository"], self.manifest["commit_sha"], self.store,
                         published.name, expected_profile=compatibility_profile(self.manifest))


if __name__ == "__main__":
    unittest.main()
