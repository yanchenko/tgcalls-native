import hashlib
import importlib.util
import json
import platform
import subprocess
import sys
from unittest.mock import patch
import pathlib
import tempfile
import unittest
import tarfile

spec = importlib.util.spec_from_file_location("package_native", pathlib.Path(__file__).with_name("package-native.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class PackageFixture(unittest.TestCase):
    def test_reproducible_order_and_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = pathlib.Path(tmp) / "a.tar.gz", pathlib.Path(tmp) / "b.tar.gz"
            m.pack({"z": b"123", "a": b"xyz"}, a)
            m.pack({"a": b"xyz", "z": b"123"}, b)
            self.assertEqual(a.read_bytes(), b.read_bytes())
            with tarfile.open(a) as tar:
                self.assertEqual(tar.getnames(), ["a", "z"])
                for f in tar:
                    self.assertEqual((f.uid, f.gid, f.mode, f.mtime), (0, 0, 0o644, 0))
                self.assertEqual(tar.extractfile("z").read(), b"123")


    @unittest.skipUnless(sys.platform == "linux" and platform.machine() in ("aarch64", "x86_64"),
                         "native Linux ELF fixture")
    def test_package_native_elf_and_architecture(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            source = root / "fixture.c"
            source.write_text("int candidate_fixture(void) { return 0; }\n")
            library = root / "libtgcalls_native_shim.so"
            subprocess.run(["cc", "-shared", "-fPIC", str(source), "-o", str(library)], check=True)

            # This is an actual native ELF fixture for package metadata only,
            # never evidence of the Telegram engine or duplex media.
            archive = root / "candidate.tar.gz"
            m.main(library, archive)
            host = platform.machine()
            with tarfile.open(archive) as tar:
                manifest = json.loads(tar.extractfile("manifest.json").read())
                self.assertEqual(manifest["target"], host + "-unknown-linux-gnu")
                self.assertEqual(manifest["files_sha256"][m.LIB], hashlib.sha256(library.read_bytes()).hexdigest())
                self.assertEqual(manifest["status"], "internal-validation-only-not-distribution-approved")
                if host == "x86_64":
                    name = "linux-x86-harness.patch"
                    data = tar.extractfile(name).read()
                    self.assertEqual(data, (m.ROOT / "native" / name).read_bytes())
                    self.assertEqual(manifest["files_sha256"][name], hashlib.sha256(data).hexdigest())
                    for name, expected in {
                        "licenses/svt-av1/LICENSE-BSD2.md": "c582fcbeb9cf972a60d298bfaf41dc5adff2dd14208946edcb9bb56a281e8438",
                        "licenses/svt-av1/PATENTS.md": "20678ab10402659106dc4c147c97b2a6e94b5c0695415e15a8f195ebc3547922",
                    }.items():
                        self.assertEqual(hashlib.sha256(tar.extractfile(name).read()).hexdigest(), expected)
                        self.assertEqual(manifest["files_sha256"][name], expected)

            # An ELF object from another architecture must not be labelled as native.
            other = "x86_64" if host == "aarch64" else "aarch64"
            with patch("platform.machine", return_value=other), self.assertRaises(SystemExit):
                m.main(library, root / "wrong-architecture.tar.gz")
            self.assertFalse((root / "wrong-architecture.tar.gz").exists())


if __name__ == "__main__":
    unittest.main()
