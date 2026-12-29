#!/usr/bin/env bash
# Check a locally built Mac ARM64 shim. No calls/accounts/network or native rebuild.
set -euo pipefail
[[ "$(uname -s)-$(uname -m)" = Darwin-arm64 ]]
root="$(cd "$(dirname "$0")/.." && pwd)"
library="$(cd "$(dirname "${1:?local dylib path required}")" && pwd)/$(basename "$1")"
[[ "$(basename "$library")" = libtgcalls_native_shim.dylib && -f "$library" ]]
[[ "$(lipo -archs "$library")" = arm64 ]]
[[ "$(otool -D "$library" | tail -n +2)" = @rpath/libtgcalls_native_shim.dylib ]]
python3 "$root/scripts/check-exports.py" "$library"
otool -L "$library"
xcrun vtool -show-build "$library"
shasum -a 256 "$library"
printf 'Native dylib bytes: '
stat -f '%z' "$library"

# No upstream checkout/build tools in consumer source. New target and copied
# library, so linking and loading cannot silently reuse the build target.
dir="$(mktemp -d)"
trap 'rm -rf "$dir"' EXIT
mkdir "$dir/library" "$dir/source"
cp "$library" "$dir/library/"
cmp "$library" "$dir/library/libtgcalls_native_shim.dylib"
git -C "$root" archive HEAD | tar -xf - -C "$dir/source"
cd "$dir/source"
export TGCALLS_NATIVE_LIB_DIR="$dir/library"
export CARGO_TARGET_DIR="$dir/target"
cargo +1.96.0 test --features native --locked --offline --test loader_smoke --no-run --message-format=json > "$dir/loader.jsonl"
exe="$(python3 -c 'import json,sys; print(next(o["executable"] for l in open(sys.argv[1]) if (o:=json.loads(l)).get("target",{}).get("name")=="loader_smoke" and o.get("executable")))' "$dir/loader.jsonl")"
# Fail closed if the hosted Mac cannot deny network access. The local bind
# sentinel makes the denial observable before loading any native library.
# This is network-only confinement, not a general filesystem sandbox.
python3 - "$exe" "$TGCALLS_NATIVE_LIB_DIR" "$dir" <<'PYSMOKE'
import pathlib
import shutil
import subprocess
import sys

exe, libdir, home = sys.argv[1:]
sandbox = pathlib.Path("/usr/bin/sandbox-exec")
assert sandbox.is_file(), "network-denied sandbox-exec unavailable"
profile = "(version 1) (allow default) (deny network*)"
base = [str(sandbox), "-p", profile, "/usr/bin/env", "-i",
        "PATH=/usr/bin:/bin", "HOME=" + home]
python = shutil.which("python3")
assert python
sentinel = """
import errno
import socket
try:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
except OSError as exc:
    assert exc.errno in (errno.EPERM, errno.EACCES), exc
    print("PASS local socket creation/bind denied")
else:
    raise SystemExit("sandbox failed to deny local socket bind")
"""
subprocess.run(base + [python, "-c", sentinel], timeout=15, check=True)
# Loader only: safe ABI/version getters; no Call, signaling or media.
subprocess.run(base + ["DYLD_LIBRARY_PATH=" + libdir, exe, "--nocapture"],
               timeout=30, check=True)
PYSMOKE
cargo +1.96.0 test --features native --locked --offline --test synthetic_duplex --no-run
echo 'PASS Mac ARM64 loader and fresh consumer link (PCM not tested)'
