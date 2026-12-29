#!/usr/bin/env python3
"""Official CLI exit code alone is not enough; require both audible counts."""
import pathlib
import re
import sys

text = pathlib.Path(sys.argv[1]).read_text(errors="replace")
match = re.search(r"Audio heard:\s+caller (\d+) frames .*?, callee (\d+) frames", text)
if not match or min(map(int, match.groups())) < 30:
    raise SystemExit("official loopback lacks two-sided audible evidence")
print(f"Official synthetic CLI audible frames: {match[1]}/{match[2]}")
