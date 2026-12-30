"""Bounded archive and immutable producer checks, no native build or network."""
import importlib.util
import io
import tarfile
import json
import pathlib
import tempfile
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location("native_artifact", pathlib.Path(__file__).with_name("native-artifact.py"))
m = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(m)

COMMIT = "1" * 40
PRODUCER = {"repository": m.REPOSITORY, "commit": COMMIT, "run_id": "42",
            "run_attempt": "1", "workflow": m.WORKFLOW}
ELF = (["libc.so.6"], ["GLIBC_2.38"])


class ArtifactFixture(unittest.TestCase):
    def payload(self):
        files = {name: b"fixture" for name in m.PAYLOAD}
        for name in ("upstream-lock.json", "harness-lock.json"):
            files[name] = (m.ROOT / name).read_bytes()
        files["tgcalls_native.h"] = (m.ROOT / "crates/tgcalls-native-sys/include/tgcalls_native.h").read_bytes()
        manifest = {"format": 2, "status": m.STATUS, "distribution_approved": False,
                    "source_commit": COMMIT, "producer": PRODUCER, "target": m.TARGET,
                    "abi_version": m.ABI, "library_bytes": len(files[m.package.LIB]),
                    "elf_needed": ELF[0], "elf_versions": ELF[1],
                    "toolchain": {"rust": "rustc 1.96.0 (fixture)", "compiler": "clang fixture",
                                  "builder_os": "Ubuntu fixture"},
                    "files_sha256": {p: m.package.digest(v) for p, v in files.items()}}
        files["manifest.json"] = json.dumps(manifest).encode()
        return files

    def run_fixture(self, mutate=None, purpose="internal", expected_run="42", digest_override=None):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            archive, output = root / "fixture.tar.gz", root / "output"
            files = self.payload()
            if mutate:
                mutate(files)
            m.package.pack(files, archive)
            with patch.object(m, "producer_context", return_value=PRODUCER), patch.object(
                m, "verify_binary", return_value=ELF
            ):
                m.verify(archive, output, digest_override or m.sha_file(archive), COMMIT, expected_run, "1", purpose)
            self.assertEqual(set(p.name for p in output.iterdir()), m.MEMBERS)

    def test_exact_internal_roundtrip(self):
        self.run_fixture()

    def test_cross_run_disabled_before_archive_read(self):
        with self.assertRaisesRegex(ValueError, "distribution gate"):
            m.verify(pathlib.Path("/nonexistent"), pathlib.Path("/nonexistent"), "0"*64,
                     COMMIT, "42", "1", "cross-run")

    def test_internal_run_mismatch(self):
        with self.assertRaisesRegex(ValueError, "same producer run"):
            self.run_fixture(expected_run="43")

    def test_digest_and_inventory(self):
        with self.assertRaisesRegex(ValueError, "digest/size"):
            self.run_fixture(digest_override="0"*64)
        with self.assertRaisesRegex(ValueError, "unexpected archive member"):
            self.run_fixture(lambda f: f.update({"../escape": b"no"}))
        with self.assertRaisesRegex(ValueError, "incomplete archive inventory"):
            self.run_fixture(lambda f: f.pop("LICENSE"))

    def test_corrupt_member_and_incomplete_hashes(self):
        with self.assertRaisesRegex(ValueError, "member digest"):
            self.run_fixture(lambda f: f.update({"LICENSE": b"corrupt"}))
        def remove_hash(f):
            manifest = json.loads(f["manifest.json"])
            manifest["files_sha256"].pop("LICENSE")
            f["manifest.json"] = json.dumps(manifest).encode()
        with self.assertRaisesRegex(ValueError, "checksum inventory"):
            self.run_fixture(remove_hash)

    def test_manifest_cannot_authorize_distribution(self):
        def approve(f):
            manifest = json.loads(f["manifest.json"])
            manifest["distribution_approved"] = True
            f["manifest.json"] = json.dumps(manifest).encode()
        with self.assertRaisesRegex(ValueError, "distribution state"):
            self.run_fixture(approve)

    def test_extended_metadata_rejected_before_body(self):
        # Even valid GNU/PAX archive extensions are not part of our format.
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            archive, output = root / "extended.tar.gz", root / "output"
            output.mkdir()
            with tarfile.open(archive, "w:gz", format=tarfile.USTAR_FORMAT) as tar:
                info = tarfile.TarInfo("metadata")
                info.type = tarfile.XHDTYPE
                data = b"x" * (m.MAX_METADATA + 1)
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
            with self.assertRaisesRegex(ValueError, "unexpected archive member"):
                m.unpack(archive, output)
            self.assertEqual(list(output.iterdir()), [])

    def test_producer_context(self):
        env = {"GITHUB_REPOSITORY": m.REPOSITORY, "GITHUB_SHA": COMMIT, "GITHUB_RUN_ID": "42",
               "GITHUB_RUN_ATTEMPT": "1", "GITHUB_WORKFLOW_REF":
                   f"{m.REPOSITORY}/{m.WORKFLOW}@refs/heads/fixture"}
        with patch.object(m, "git_head", return_value=COMMIT):
            self.assertEqual(m.producer_context(env), PRODUCER)
            with self.assertRaisesRegex(ValueError, "workflow"):
                m.producer_context(dict(env, GITHUB_WORKFLOW_REF="other/workflow"))


if __name__ == "__main__":
    unittest.main()
