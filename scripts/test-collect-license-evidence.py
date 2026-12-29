import importlib.util
import pathlib
import subprocess
import tarfile
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("collect", pathlib.Path(__file__).with_name("collect-license-evidence.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class EvidenceFixture(unittest.TestCase):
    def test_notice_discovery_and_selected_clean_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = pathlib.Path(tmp)
            root = base / "repo"
            root.mkdir()
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            (root / "src").mkdir()
            (root / "src" / "LICENSE.md").write_text("test notice")
            (root / "src" / "code.c").write_text("int main(void) { return 0; }")
            (root / "outside.txt").write_text("outside scope")
            subprocess.run(["git", "-C", str(root), "add", "."], check=True)
            subprocess.run(["git", "-C", str(root), "-c", "user.name=Fixture", "-c",
                            "user.email=fixture@example.invalid", "commit", "-qm", "fixture"], check=True)
            (root / "src" / "untracked-secret.txt").write_text("fake not public")
            notices = m.notice_index(root, "fixture", ["src"])
            self.assertEqual([x["path"] for x in notices], ["src/LICENSE.md"])
            archive = base / "test.tar.gz"
            m.archive(root, archive, ["src"])
            with tarfile.open(archive) as t:
                self.assertEqual(sorted(x.name for x in t if x.isfile()), ["src/LICENSE.md", "src/code.c"])


if __name__ == "__main__":
    unittest.main()
