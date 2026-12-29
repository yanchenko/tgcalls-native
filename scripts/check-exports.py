#!/usr/bin/env python3
"""Require precisely the C ABI exports for the linked candidate library."""
import pathlib
import platform
import subprocess
import sys

path = pathlib.Path(__file__).resolve().parent.parent / "native/exports.txt"
expected = set(path.read_text().splitlines())
if platform.system() == "Linux":
    expected = {x.removeprefix("_") for x in expected}
    lines = subprocess.check_output(["nm", "-D", "--defined-only", "--format=posix", sys.argv[1]], text=True)
    actual = {line.split()[0] for line in lines.splitlines() if line.strip()}
elif platform.system() == "Darwin":
    lines = subprocess.check_output(["nm", "-gU", "-j", sys.argv[1]], text=True)
    actual = {line.strip() for line in lines.splitlines() if line.strip()}
else:
    raise SystemExit("unsupported exported-symbol verification platform")
if expected != actual:
    raise SystemExit(f"C ABI export mismatch: missing={sorted(expected-actual)}, extra={sorted(actual-expected)}")
print(f"exact C ABI exports: {len(actual)}")
