import hashlib
import importlib.util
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


if __name__ == "__main__":
    unittest.main()
