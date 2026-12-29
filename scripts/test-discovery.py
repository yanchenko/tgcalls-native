#!/usr/bin/env python3
"""Offline unit tests for lock pin extraction and fail-closed disagreement."""
import importlib.util
import pathlib
import unittest

spec = importlib.util.spec_from_file_location("discovery", pathlib.Path(__file__).with_name("discover-release.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
S = "b" * 40


class TestPins(unittest.TestCase):
    def files(self):
        return [
            f"cd tg_owt\n  git checkout {S}",
            f"git remote add origin https://github.com/desktop-app/tg_owt.git\ngit fetch --depth=1 origin {S}\ngit reset --hard FETCH_HEAD",
            f"source: https://github.com/desktop-app/tg_owt.git\nsource-depth: 1\nsource-commit: {S}",
            f'WEBRTC: "{S}"',
        ]

    def test_consensus(self):
        self.assertEqual(m.webrtc_pin(self.files()), S)

    def test_disagreement(self):
        files = self.files()
        files[-1] = f'WEBRTC: "{"a" * 40}"'
        with self.assertRaises(ValueError):
            m.webrtc_pin(files)

    def test_non_matching(self):
        with self.assertRaises(ValueError):
            m.webrtc_pin(["missing", "", "", ""])

    def test_tag_validation_before_network(self):
        for invalid in ["master", "v7.5.4-rc", "v7.5.4\n", "refs/tags/v7.5.4"]:
            with self.assertRaises(ValueError):
                m.discover(invalid)


if __name__ == "__main__":
    unittest.main()
