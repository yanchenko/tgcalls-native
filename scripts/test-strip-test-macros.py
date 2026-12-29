#!/usr/bin/env python3
"""Ensure the build patch is narrow and refuses an unexpected upstream graph."""
import pathlib
import subprocess
import sys
import tempfile
import unittest

script = pathlib.Path(__file__).with_name("strip-test-macros.py")
original = '''before
    name = "tgcalls_core",
        "-DTGCALLS_ALLOW_EXTERNAL_WASM_CORE=1",
        "-DTGCALLS_ALLOW_TEST_KNOBS=1",
        "-DKEEP_THIS=1",
broadcast_audio_copts
        "-DTGCALLS_ALLOW_TEST_KNOBS=1",
'''
expected = '''before
    name = "tgcalls_core",
        "-DKEEP_THIS=1",
broadcast_audio_copts
        "-DTGCALLS_ALLOW_TEST_KNOBS=1",
'''


class TestPatch(unittest.TestCase):
    def run_patch(self, source):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "BUILD"
            path.write_text(source)
            result = subprocess.run([sys.executable, str(script), str(path)], capture_output=True)
            return result.returncode, path.read_text()

    def test_exact_scope(self):
        code, result = self.run_patch(original)
        self.assertEqual(code, 0)
        self.assertEqual(result, expected)

    def test_missing_flag_never_writes(self):
        source = original.replace('        "-DTGCALLS_ALLOW_EXTERNAL_WASM_CORE=1",\n', '')
        code, result = self.run_patch(source)
        self.assertNotEqual(code, 0)
        self.assertEqual(result, source)

    def test_extra_flag_never_writes(self):
        source = original.replace('        "-DKEEP_THIS=1",', '        "-DTGCALLS_ALLOW_EXTERNAL_WASM_CORE=2",')
        code, result = self.run_patch(source)
        self.assertNotEqual(code, 0)
        self.assertEqual(result, source)


if __name__ == "__main__":
    unittest.main()
