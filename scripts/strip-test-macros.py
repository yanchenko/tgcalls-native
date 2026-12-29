#!/usr/bin/env python3
"""Remove exact dev-only flags from pinned iOS tgcalls_core host target."""
import pathlib
import sys

path = pathlib.Path(sys.argv[1])
source = path.read_text()
begin = source.index('name = "tgcalls_core"')
end = source.index("broadcast_audio_copts", begin)
before, target, after = source[:begin], source[begin:end], source[end:]
for name in ("TGCALLS_ALLOW_EXTERNAL_WASM_CORE", "TGCALLS_ALLOW_TEST_KNOBS"):
    line = f'        "-D{name}=1",\n'
    if target.count(line) != 1:
        raise SystemExit(f"unexpected pinned graph: {name} must occur exactly once in tgcalls_core")
    target = target.replace(line, "")
    if f'"-D{name}' in target:
        raise SystemExit(f"still enabled: {name}")
path.write_text(before + target + after)
